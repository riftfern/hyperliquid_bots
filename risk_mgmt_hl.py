from operator import pos
from ssl import ALERT_DESCRIPTION_BAD_CERTIFICATE_HASH_VALUE
from numpy import info, is_busday

import nice_funcs as n
import dont_share as d
from eth_account.signers.local import LocalAccount
import eth_account
import json, time
from hyperliquid.info import Info
from hyperliquid.exchange import Exchange
from hyperliquid.utils import constants
import ccxt
import pandas as pd
import datetime
import schedule
import requests

symbol = "FARTCOIN"
max_loss = -5
target = 4
acct_min = 9
timeframe = "4h"
size = 25
coin = symbol
secret_key = d.private_key
account = eth_account.Account.from_key(secret_key)


def bot():

    print("this is our bot")

    print("controlling risk with our pnl close")

    # check pnl close
    n.pnl_close(symbol, target, max_loss, account)

    acct_val = float(n.acct_bal(account))

    if acct_val < acct_min:
        print(f"account value is{acct_val} and closing because low is {acct_min}")
        n.kill_switch(symbol, account)


bot()
