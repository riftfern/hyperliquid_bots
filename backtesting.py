import pandas as pd
import numpy as np
import ccxt

# CONFIG
symbol = "BTC/USDT"
timeframe = "1h"
start_balance = 1000
trailing_stop_pct = 0.04  # 4% trailing stop

# TEST PERIODS (uncomment one) - fetch_start needs 200+ days before start_date for SMA200
# Bull Run 2020-2021
fetch_start = "2020-01-01"; start_date = "2020-10-01"; end_date = "2021-04-01"
# Bear Market 2022
# fetch_start = "2021-01-01"; start_date = "2022-01-01"; end_date = "2022-12-31"
# Sideways 2023
# fetch_start = "2022-05-01"; start_date = "2023-03-01"; end_date = "2023-09-01"

print(f"--- Backtesting VWAP Reclaim for {symbol} ({start_date} to {end_date}) ---")

# Fetch candles from OKX
def fetch_candles(symbol, timeframe, start_date, end_date):
    exchange = ccxt.okx()
    since = exchange.parse8601(f"{start_date}T00:00:00Z")
    end_ts = exchange.parse8601(f"{end_date}T00:00:00Z")

    all_candles = []
    while since < end_ts:
        candles = exchange.fetch_ohlcv(symbol, timeframe, since, limit=1000)
        if not candles:
            break
        all_candles.extend(candles)
        since = candles[-1][0] + 1

    df = pd.DataFrame(all_candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df = df[df['timestamp'] <= end_date]
    return df

# 1. FETCH DAILY DATA (for Golden Cross filter)
print("Fetching daily data for Golden Cross filter...")
df_daily = fetch_candles(symbol, '1d', fetch_start, end_date)
df_daily['SMA50'] = df_daily['close'].rolling(window=50).mean()
df_daily['SMA200'] = df_daily['close'].rolling(window=200).mean()
df_daily['golden_cross'] = df_daily['SMA50'] > df_daily['SMA200']
df_daily['date'] = df_daily['timestamp'].dt.date
print(f"Daily candles: {len(df_daily)}")

# 2. FETCH HOURLY DATA (for entry signals)
print("Fetching hourly data...")
df = fetch_candles(symbol, timeframe, fetch_start, end_date)
print(f"Hourly candles: {len(df)}")

# 3. ADD INDICATORS TO HOURLY DATA
# Daily VWAP (resets each day)
df['date'] = df['timestamp'].dt.date
df['typical_price'] = (df['high'] + df['low'] + df['close']) / 3
df['tp_vol'] = df['typical_price'] * df['volume']
df['cum_tp_vol'] = df.groupby('date')['tp_vol'].cumsum()
df['cum_vol'] = df.groupby('date')['volume'].cumsum()
df['VWAP'] = df['cum_tp_vol'] / df['cum_vol']
df['SMA200'] = df['close'].rolling(window=200).mean()
df['vol_sma20'] = df['volume'].rolling(window=20).mean()

# 4. MERGE DAILY GOLDEN CROSS INTO HOURLY DATA
# For each hourly bar, get the previous day's golden cross status
daily_gc = df_daily[['date', 'golden_cross', 'SMA50', 'SMA200']].copy()
daily_gc.columns = ['date', 'daily_golden_cross', 'daily_SMA50', 'daily_SMA200']
# Shift by 1 day - we can only know yesterday's close
daily_gc['date'] = pd.to_datetime(daily_gc['date']) + pd.Timedelta(days=1)
daily_gc['date'] = daily_gc['date'].dt.date
df = df.merge(daily_gc, on='date', how='left')

# Filter to backtest period
df = df[df['timestamp'] >= start_date].reset_index(drop=True)
print(f"Backtest candles: {len(df)}")

# Check Golden Cross status in period
gc_pct = df['daily_golden_cross'].sum() / len(df) * 100
print(f"Golden Cross active: {gc_pct:.1f}% of period")

# 5. SIGNAL LOGIC
df['prev_close'] = df['close'].shift(1)
df['prev_vwap'] = df['VWAP'].shift(1)

df['signal'] = np.where(
    (df['prev_close'] < df['prev_vwap']) &      # VWAP Reclaim
    (df['close'] > df['VWAP']) &
    (df['close'] > df['SMA200']) &               # 1H Bull Filter
    (df['volume'] > df['vol_sma20']) &           # Volume Filter
    (df['daily_golden_cross'] == True),          # GOLDEN CROSS FILTER
    1, 0
)

# 6. SIMULATE TRADES WITH TRAILING STOP
trades = []
in_position = False
entry_price = 0
highest_since_entry = 0

for i in range(len(df)):
    row = df.iloc[i]

    if in_position:
        highest_since_entry = max(highest_since_entry, row['high'])
        stop_price = highest_since_entry * (1 - trailing_stop_pct)

        if row['close'] < stop_price:
            exit_price = row['close']
            pnl_pct = (exit_price - entry_price) / entry_price
            trades.append({
                'entry_time': entry_time,
                'exit_time': row['timestamp'],
                'entry_price': entry_price,
                'exit_price': exit_price,
                'highest': highest_since_entry,
                'pnl_pct': pnl_pct,
                'bars_held': i - entry_idx
            })
            in_position = False

    elif row['signal'] == 1 and not in_position:
        in_position = True
        entry_price = row['close']
        entry_time = row['timestamp']
        entry_idx = i
        highest_since_entry = row['high']

trades_df = pd.DataFrame(trades)

# 7. RESULTS
print(f"\nTotal Trades: {len(trades_df)}")
if len(trades_df) > 0:
    wins = trades_df[trades_df['pnl_pct'] > 0]
    win_rate = len(wins) / len(trades_df) * 100
    avg_return = trades_df['pnl_pct'].mean() * 100
    avg_bars = trades_df['bars_held'].mean()

    print(f"Win Rate: {win_rate:.2f}%")
    print(f"Avg Return/Trade: {avg_return:.2f}%")
    print(f"Avg Hold Time: {avg_bars:.0f} bars ({avg_bars:.1f} hours)")
    print(f"Best Trade: {trades_df['pnl_pct'].max() * 100:.2f}%")
    print(f"Worst Trade: {trades_df['pnl_pct'].min() * 100:.2f}%")

    trades_df['cum_return'] = (1 + trades_df['pnl_pct']).cumprod()
    final_balance = start_balance * trades_df['cum_return'].iloc[-1]
    print(f"\nFinal Balance: ${start_balance} -> ${final_balance:.2f} ({(final_balance/start_balance - 1) * 100:.1f}%)")
else:
    print("No trades found.")
