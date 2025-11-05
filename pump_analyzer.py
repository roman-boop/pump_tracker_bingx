import time
import requests
import json
import os
import hmac
from hashlib import sha256
from bingx_client_new import BingxClient

bx = BingxClient('', '')

# === НАСТРОЙКИ ===
CMC_API_KEY = ""
MAX_CAP = 100_000_000        # < 100M USD
USE_VOLUME_FILTER = False    # Только mcap
PUMP_THRESHOLD = 0.05        # +5%
CHECK_INTERVAL = 300         # 5 минут
BINGX_BASE_URL = "https://open-api.bingx.com"
CMC_BATCH_SIZE = 1000
CACHE_FILE = "cmc_cache.json"
user_id = 123321

SECRETKEY = ''
APIKEY = ''
# === КЭШ ===
market_cap_cache = {}

import telebot
TOKEN = ""
bot = telebot.TeleBot(TOKEN)


def load_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, 'r') as f:
                global market_cap_cache
                market_cap_cache = json.load(f)
            print(f"Загружен кэш: {len(market_cap_cache)} записей.")
            return True
        except Exception as e:
            print(f"Ошибка кэша: {e}")
    return False

def save_cache():
    try:
        with open(CACHE_FILE, 'w') as f:
            json.dump(market_cap_cache, f)
        print(f"Кэш сохранён.")
    except Exception as e:
        print(f"Ошибка сохранения: {e}")

def get_sign(api_secret, payload):
    signature = hmac.new(api_secret.encode("utf-8"), payload.encode("utf-8"), digestmod=sha256).hexdigest()
    return signature
#################################################### bingx demo block
def parseParam(paramsMap):
    sortedKeys = sorted(paramsMap)
    paramsStr = "&".join(["%s=%s" % (x, paramsMap[x]) for x in sortedKeys])
    if paramsStr != "": 
     return paramsStr+"&timestamp="+str(int(time.time() * 1000))
    else:
     return paramsStr+"timestamp="+str(int(time.time() * 1000))



def send_request(method, path, urlpa, payload):
    url = "%s%s?%s&signature=%s" % (BINGX_BASE_URL, path, urlpa, get_sign(SECRETKEY, urlpa))
    print(url)
    headers = {
        'X-BX-APIKEY': APIKEY,
    }
    response = requests.request(method, url, headers=headers, data=payload)
    return response.text

def get2candles(symbol):
    payload = {}
    path = '/openApi/swap/v1/market/markPriceKlines'
    method = "GET"
    paramsMap = {
    "symbol": str(symbol),
    "interval": "5m",
    "limit": "2",
}
    paramsStr = parseParam(paramsMap)
    return send_request(method, path, paramsStr, payload)

####################################################



def preload_cmc_all_coins(max_cap=100_000_000):
    if load_cache():
        low_keys = [k for k, v in market_cap_cache.items() if 0 < v < max_cap]
        print(f"Из кэша: {len(low_keys)} low-cap.")
        return True

    print("Загружаем low-cap с CMC...")
    headers = {"X-CMC_PRO_API_KEY": CMC_API_KEY}
    market_cap_cache.clear()
    all_coins = []
    start = 1

    while True:
        try:
            url = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/map"
            params = {"start": start, "limit": 5000}
            resp = requests.get(url, headers=headers, params=params, timeout=15)
            if resp.status_code != 200:
                break
            batch = resp.json().get("data", [])
            if not batch:
                break
            all_coins.extend(batch)
            start += 5000
            time.sleep(1.2)
        except:
            break

    low_count = 0
    ids = [str(c["id"]) for c in all_coins]
    for i in range(0, len(ids), CMC_BATCH_SIZE):
        batch = ids[i:i + CMC_BATCH_SIZE]
        try:
            url = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/quotes/latest"
            params = {"id": ",".join(batch), "convert": "USD"}
            resp = requests.get(url, headers=headers, params=params, timeout=15)
            if resp.status_code != 200:
                continue
            for coin_data in resp.json().get("data", {}).values():
                cap = coin_data.get("quote", {}).get("USD", {}).get("market_cap", 0)
                if 0 < cap < max_cap:
                    sym = coin_data.get("symbol", "").upper()
                    slug = coin_data.get("slug", "").upper()
                    if sym and sym not in market_cap_cache:
                        market_cap_cache[sym] = cap
                    if slug != sym and slug not in market_cap_cache:
                        market_cap_cache[slug] = cap
                    low_count += 1
            print(f"Батч {i//CMC_BATCH_SIZE + 1}: +{low_count} low-cap")
            time.sleep(0.18)
        except:
            pass

    save_cache()
    print(f"Найдено {low_count} low-cap.")
    return low_count > 0

# === BINGX ФЬЮЧЕРСЫ (SWAP v2) ===
def get_bingx_futures_symbols():
    """Все активные USDT perpetual фьючерсы (category=UM)."""
    try:
        url = f"{BINGX_BASE_URL}/openApi/swap/v2/quote/contracts"
        params = {"category": "UM"}  # ← ВАЖНО: USDT-Margined
        resp = requests.get(url, params=params, timeout=10)
        
        
        if resp.status_code != 200:
            print(f"HTTP {resp.status_code}: {resp.text[:200]}")
            return []

        data = resp.json()

        if data.get("code") != 0:
            print(f"Error: {data.get('msg')}")
            return []

        contracts = data.get("data", [])
        symbols = [c["symbol"] for c in contracts if c.get("symbol", "").endswith("-USDT")]
        
        print(f"{len(symbols)} фьючерсных USDT-пар (UM).")
        return symbols

    except Exception as e:
        print(f"Ошибка: {e}")
        return []

def _public_request(path: str, params=None, timeout: int = 10):
    if True:
        url = f"{BINGX_BASE_URL}{path}"
        r = requests.get(url, params=params, timeout=timeout)
        r.raise_for_status()
        return r.json()
    
    
def get_mark_price( symbol=None):
    if True:
        path = "/openApi/swap/v2/quote/premiumIndex"
        s = symbol or symbol
        params = {'symbol': s}
        try:
            data = _public_request(path, params)
            if data.get('code') == 0 and 'data' in data:
                # проверяем, что data это список
                if isinstance(data['data'], list) and len(data['data']) > 0:
                    mark_price = data['data'][0].get('markPrice')
                    return float(mark_price) if mark_price is not None else None
                elif isinstance(data['data'], dict):
                    mark_price = data['data'].get('markPrice')
                    return float(mark_price) if mark_price is not None else None
            return None
        except Exception as e:
            return None

print(get_mark_price('BTC-USDT'))


def get_5min_change(symbol):
    """Изменение за 5 мин через get2candles() + json.loads."""
    try:
        raw_data = get2candles(symbol)  # ← строка JSON
        
        # Преобразуем строку в словарь
        try:
            data = json.loads(raw_data)
        except json.JSONDecodeError as e:
            print(f"[JSON ERROR {symbol}]: {e} | Raw: {raw_data[:200]}")
            return None

        if data.get("code") != 0:
            print(f"[ERROR get2candles {symbol}]: code {data.get('code')} - {data.get('msg')}")
            return None

        klines = data.get("data", [])
        if len(klines) < 2:
            print(f"[WARN {symbol}]: меньше 2 свечей: {klines}")
            return None

        current_candle = klines[0]
        previous_candle = klines[1]

        close_now = float(current_candle["close"])
        close_prev = float(previous_candle["close"])

        change = (close_now - close_prev) / close_prev if close_prev > 0 else 0

        print(f"[OK] {symbol}: ${close_now:.6f} | {change*100:+.2f}%")
        return {"price": close_now, "change_5min": change}

    except Exception as e:
        print(f"[EXCEPTION get2candles {symbol}]: {e}")
        return None

def filter_active_futures(symbols):
    """Только активные фьючерсы (mark price > 0)."""
    print("Фильтруем активные фьючерсы...")
    active = []
    for s in symbols:
        price = get_mark_price(s)
        if price and price > 0:
            active.append(s)
            print(f"{s}: ${price:.6f}")
        else:
            print(f"{s}: неактивен")
        time.sleep(0.5)
    print(f"Активных: {len(active)}")
    return active

def get_low_cap_symbols(bingx_symbols, max_cap=100_000_000):
    low_cap = []
    for s in bingx_symbols:
        base = s.replace("-USDT", "").upper()
        if base in ["USDT", "BUSD", "USDC", "DAI", "TUSD", "FDUSD", "USDP"]:
            continue
        cap = market_cap_cache.get(base) or market_cap_cache.get(base.lower())
        if cap and 0 < cap < max_cap:
            low_cap.append(s)
            print(f"{s}: {cap:,.0f} USD mcap")
    print(f"Найдено {len(low_cap)} low-cap фьючерсов.")
    return low_cap

# === МОНИТОРИНГ (5min change) ===
def monitor_pumps(symbols, threshold=0.05, interval=300):
    print(f"\nМониторинг {len(symbols)} фьючерсов (+{threshold*100:.1f}% за 5 мин)")
    while True:
        print(f"\n--- [{time.strftime('%H:%M:%S')}] Mark Price (5min) ---")
        prices_old = {}
        for s in symbols:
            data = get_5min_change(s)
            if data and data["price"] > 0:
                prices_old[s] = data["price"]
                change = data["change_5min"] * 100
                print(f"{s}: ${data['price']:.6f} | {change:+.2f}%")
            else:
                print(f"{s}: нет данных")
            time.sleep(0.5)

        time.sleep(interval)

        pumps = []
        for s in prices_old:
            data = get_5min_change(s)
            if data and data["price"] > 0:
                change = (data["price"] - prices_old[s]) / prices_old[s]
                if change >= threshold:
                    token = s.replace("-USDT", "")
                    pumps.append((token, change, prices_old[s], data["price"]))
            time.sleep(0.5)
        
        for token, ch, o, n in pumps:
            print(f"{token} пампится! +{ch*100:.2f}% за 5 мин (${o:.6f} → ${n:.6f})")
            bot.send_message(user_id, f"{token} пампится! +{ch*100:.2f}% за 5 мин (${o:.6f} → ${n:.6f})")
            

# === MAIN ===
if __name__ == "__main__":
    bot.send_message(user_id, 'bot is running')
    print("BingX Futures Pump Monitor (mcap + 5min mark price)")
    print("Тест фьючерсов:")
    symbols = get_bingx_futures_symbols()
    print(f"Первые 5: {symbols[:5]}")
    
    if symbols:
        print(f"Mark price {symbols[0]}: {get_mark_price(symbols[0])}")
        print(f"5min change {symbols[0]}: {get_5min_change(symbols[0])}")
    # 1. Фьючерсы
    all_symbols = get_bingx_futures_symbols()
    if not all_symbols:
        exit()

    # 2. CMC mcap
    if not preload_cmc_all_coins(MAX_CAP):
        exit()

    # 3. Low-cap
    symbols = get_low_cap_symbols(all_symbols, MAX_CAP)
    if not symbols:
        print("0 low-cap. Увеличь MAX_CAP.")
        exit()

    # 4. Только активные
    symbols = filter_active_futures(symbols)
    if not symbols:
        print("Нет активных.")
        exit()

    # 5. Мониторинг
    monitor_pumps(symbols, PUMP_THRESHOLD, CHECK_INTERVAL)