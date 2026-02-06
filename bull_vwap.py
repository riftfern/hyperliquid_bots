import nice_funcs as n
import dont_share as d
import time
import schedule
import pandas as pd
from eth_account import Account

# --- CONFIGURATION ---
symbol = "BTC"
timeframe = "1h"       # Entry Timeframe
usd_size = 15          # Size in USD (leaving margin buffer from $17 balance)
leverage = 3
trailing_stop_pct = 4.0  # 4% Trailing Stop

# Authenticate
account = Account.from_key(d.private_key)

def bot():
    print(f"\n--- Starting Scan for {symbol} ({time.strftime('%H:%M:%S')}) ---")
    
    # 1. LOAD STATE (The Memory)
    # We need this to remember the "High Water Mark" across restarts
    state = n.load_state()
    
    # 2. CHECK POSITIONS (The Reality)
    positions, in_pos, size, pos_sym, entry_px, pnl_perc, long = n.get_position(symbol, account)

    # 3. SYNC STATE VS REALITY
    # If the file thinks we are in a trade, but the exchange says we aren't, reset.
    if not in_pos and state.get('in_position'):
        print("Position closed externally. Resetting state file.")
        n.save_state({}) 
        state = {}

    # ====================================================
    #           RISK MANAGER (Exit Logic)
    # ====================================================
    if in_pos:
        print(f"STATUS: In Position | PnL: {pnl_perc:.2f}% | Entry: {entry_px}")

        # Get current Bid Price (Best price to sell into)
        ask, bid, l2 = n.ask_bid(symbol)
        curr_price = bid
        
        # A. Initialize High Water Mark (HWM)
        # If 'highest_price' is missing (first run after buy), set it to Entry Price
        stored_hwm = state.get('highest_price', entry_px)
        
        # B. Update HWM if price moved up
        if curr_price > stored_hwm:
            print(f"^^^ New High Water Mark! {stored_hwm} -> {curr_price}")
            state['highest_price'] = curr_price
            state['in_position'] = True
            n.save_state(state) # Save immediately to disk
            high_water_mark = curr_price
        else:
            high_water_mark = stored_hwm

        # C. Calculate Dynamic Stop Price
        # Formula: HWM * (1 - 0.04)
        stop_price = high_water_mark * (1 - (trailing_stop_pct / 100))
        
        print(f"   Current Price: {curr_price}")
        print(f"   High Water Mark: {high_water_mark}")
        print(f"   Trailing Stop: {stop_price:.2f} (Dist: {((curr_price - stop_price)/curr_price)*100:.2f}%)")

        # D. CHECK FOR EXIT
        if curr_price < stop_price:
            print(f"!!! TRAILING STOP HIT !!!")
            print(f"Price {curr_price} dropped below {stop_price}")
            
            # EXECUTE SALE
            n.kill_switch(symbol, account)
            
            # WIPE MEMORY
            n.save_state({})
            print("Position closed. State reset.")
        
        return # End cycle (don't look for new entries while in position)

    # ====================================================
    #           THE GATEKEEPER (Daily Filter)
    # ====================================================
    try:
        # Fetch DAILY data to check macro regime
        daily_df = n.get_hl_candles(symbol, '1d', limit=300)
        daily_df = n.calculate_indicators(daily_df)
        last_day = daily_df.iloc[-2] # Completed candle
        
        # Golden Cross Check: SMA 50 > SMA 200
        macro_bull = last_day['SMA50'] > last_day['SMA200']
        
        if not macro_bull:
            print(f"MACRO BEAR DETECTED (Daily SMA50 < SMA200). Sleeping.")
            return # STOP HERE.

    except Exception as e:
        print(f"Error checking daily trend: {e}")
        return

    # ====================================================
    #           THE SNIPER (1H Entry Trigger)
    # ====================================================
    print("Macro is Bullish. Checking 1H chart for entries...")
    try:
        # Fetch 1H data
        df = n.get_hl_candles(symbol, timeframe, limit=200)
        df = n.calculate_indicators(df)
        df['vol_sma'] = df['volume'].rolling(window=20).mean() # Add Vol SMA
    except Exception as e:
        print(f"Error fetching 1H data: {e}")
        return

    curr = df.iloc[-2] # Last completed candle
    prev = df.iloc[-3] # Candle before that
    
    # Logic 1: VWAP Reclaim (Was below, now above)
    reclaim = (prev['close'] < prev['VWAP']) and (curr['close'] > curr['VWAP'])
    
    # Logic 2: Short Term Trend (Price > 1H SMA 200) - Optional but recommended
    short_term_trend = curr['close'] > curr['SMA200']
    
    # Logic 3: Volume Confirmation (Vol > 20 Period Avg)
    vol_confirm = curr['volume'] > curr['vol_sma']

    print(f"   Reclaim: {reclaim} | Trend: {short_term_trend} | Volume: {vol_confirm}")

    if reclaim and short_term_trend and vol_confirm:
        print(">>> HIGH CONVICTION BUY SIGNAL <<<")
        
        ask, bid, l2 = n.ask_bid(symbol)
        size_in_coins = usd_size / bid
        
        # Execute Buy
        n.limit_order(symbol, True, size_in_coins, bid, False, account)
        
        # Initialize State immediately
        new_state = {
            'in_position': True,
            'highest_price': bid # Set initial HWM to buy price
        }
        n.save_state(new_state)
        print("Buy Order Sent & State Initialized.")

# --- RUN LOOP ---
# Run every minute to check trailing stops fast,
# even though entries are based on hourly closes.
print("Bot starting...")
bot()  # Run once immediately
schedule.every(1).minutes.do(bot)

while True:
    try:
        schedule.run_pending()
        time.sleep(1)
    except Exception as e:
        print(f"Error in main loop: {e}")
        time.sleep(10)