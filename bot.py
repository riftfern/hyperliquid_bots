from os import wait

from ccxt.static_dependencies.ethereum import big_endian_to_int
from numpy import is_busday
import dont_share as d 
import key_file

from eth_account.signers.local import LocalAccount
import eth_account
import json 
import time
from hyperliquid.info import Info
from hyperliquid.exchange import Exchange 
from hyperliquid.utils import constants
import ccxt
import pandas as pd 
import datetime
import schedule
import requests

symbol = "FARTCOIN"
timeframe = '4h'
size = 30

def ask_bid(symbol):
    url = 'https://api.hyperliquid.xyz/info'
    headers = {'Content-Type': 'application/json'}

    data = {
        'type': 'l2Book', 
        'coin': symbol
    }

    response = requests.post(url, headers=headers, data=json.dumps(data))
    l2_data = response.json()
    l2_data = l2_data['levels']

    bid = float(l2_data[0][0]['px'])
    ask = float(l2_data[1][0]['px'])

    return ask, bid, l2_data

def get_sz_px_decimals(coin):
    url = 'https://api.hyperliquid.xyz/info'
    headers = {'Content-Type': 'application/json'}
    data = {'type': 'meta'}

    response = requests.post(url, headers=headers, data=json.dumps(data))

    if response.status_code == 200:
        data = response.json()
        symbols = data['universe']
        symbol_info = next((s for s in symbols if s['name'] == coin), None)
        if symbol_info:
            sz_decimals = symbol_info['szDecimals']
        else:
            print('symbol not found')

    else:
        print('Error', response.status_code)

    ask = ask_bid(symbol)[0]

    ask_str = str(ask)
    if '.' in ask_str:
        px_decimals = len(ask_str.split('.')[1])
    else:
        px_decimals = 0

    print(f"{coin} this is the price {sz_decimals} decimals")

    return sz_decimals, px_decimals

#buy/sell order
def limit_order(coin, is_buy, sz, limit_px, reduce_only, account):
    exchange = Exchange(account, constants.MAINNET_API_URL)
    rounding = get_sz_px_decimals(coin)[0]
    sz = round(sz, rounding)

    print(f"placing limit order for {coin} {sz} @ {limit_px}")
    order_result = exchange.order(coin, is_buy, sz, limit_px, {"limit": {"tif": "Gtc"}}, reduce_only=reduce_only)

    if bool(is_buy):
        print(f"limit BUY order placed thanks moon dev, resting: {order_result['response']['data']['statuses'][0]}")
    else:
        print(f"limit SELL order placed thanks moon dev, resting: {order_result['response']['data']['statuses'][0]}")

    return order_result

coin = symbol
is_buy = True
ask, bid, l2 = ask_bid(coin)
reduce_only = False
secret_key = d.private_key
account = eth_account.Account.from_key(secret_key)


limit_order(coin, is_buy, size, bid, reduce_only, account)

time.sleep(1)

is_buy = False
reduce_only = True

limit_order(coin, is_buy, size, ask, reduce_only, account)


