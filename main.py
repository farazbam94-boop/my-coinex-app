import time
import threading
from kivymd.app import MDApp
from kivymd.uix.screen import MDScreen
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.toolbar import MDTopAppBar
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.list import MDList, TwoLineListItem
from kivy.clock import Clock
from kivy.uix.widget import Widget
from kivy.graphics import Color, Line, Rectangle
from kivy.utils import platform
import ccxt

try:
    from plyer import notification
except:
    notification = None

exchange = ccxt.coinex({'enableRateLimit': True})

# 🧠 محاسبات ریاضی هوشمند با پایتون خالص (بدون نیاز به Pandas و Numpy)
def calculate_rsi(prices, period=14):
    if len(prices) < period + 1:
        return 50
    gains = []
    losses = []
    for i in range(1, len(prices)):
        diff = prices[i] - prices[i-1]
        gains.append(diff if diff > 0 else 0)
        losses.append(abs(diff) if diff < 0 else 0)
    
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    
    if avg_loss == 0:
        return 100
        
    for i in range(period, len(prices)-1):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        
    if avg_loss == 0:
        return 100
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def calculate_bollinger_bands(prices, period=20, num_std=2.2):
    if len(prices) < period:
        return prices[-1], prices[-1], prices[-1]
    sma = sum(prices[-period:]) / period
    variance = sum((x - sma) ** 2 for x in prices[-period:]) / period
    std_dev = variance ** 0.5
    return sma + (std_dev * num_std), sma, sma - (std_dev * num_std)

def calculate_atr(highs, lows, closes, period=14):
    if len(closes) < period + 1:
        return 0
    tr_list = []
    for i in range(1, len(closes)):
        tr1 = highs[i] - lows[i]
        tr2 = abs(highs[i] - closes[i-1])
        tr3 = abs(lows[i] - closes[i-1])
        tr_list.append(max(tr1, tr2, tr3))
    return sum(tr_list[-period:]) / period

class KivyLiveChart(Widget):
    def draw_chart(self, prices, pair_name):
        self.canvas.clear()
        if not prices or len(prices) < 2:
            return
        with self.canvas:
            Color(0.12, 0.12, 0.16, 1)
            Rectangle(pos=self.pos, size=self.size)
            min_p, max_p = min(prices), max(prices)
            price_range = max_p - min_p if max_p != min_p else 1
            points = []
            num_points = len(prices)
            for i, price in enumerate(prices):
                x = self.x + (i / (num_points - 1)) * self.width
                y = self.y + 20 + ((price - min_p) / price_range) * (self.height - 40)
                points.extend([x, y])
            Color(0.0, 0.7, 1.0, 1)
            Line(points=points, width=2)

class ColoredSignalItem(TwoLineListItem):
    def __init__(self, text_color, **kwargs):
        super().__init__(**kwargs)
        self.theme_text_color = "Custom"
        self.text_color = text_color
        self.secondary_theme_text_color = "Custom"
        self.secondary_text_color = [0.85, 0.85, 0.9, 1]

class AutoSignalApp(MDApp):
    def build(self):
        self.theme_cls.theme_style = "Dark"
        self.theme_cls.primary_palette = "DeepPurple"
        screen = MDScreen()
        self.main_layout = MDBoxLayout(orientation='vertical')
        toolbar = MDTopAppBar(title="CoinEx Sniper Standalone V2")
        self.main_layout.add_widget(toolbar)
        self.status_label = MDLabel(text="Engine Starting...", halign="center", size_hint_y=None, height="40dp", theme_text_color="Secondary")
        self.main_layout.add_widget(self.status_label)
        self.chart_container = MDBoxLayout(size_hint_y=0.3, padding=[10, 5, 10, 5])
        self.my_chart = KivyLiveChart()
        self.chart_container.add_widget(self.my_chart)
        self.main_layout.add_widget(self.chart_container)
        history_header = MDLabel(text=" 📥 LIVE SIGNALS & ARCHIVE (Tap to view chart)", size_hint_y=None, height="30dp", theme_text_color="Hint")
        self.main_layout.add_widget(history_header)
        scroll = MDScrollView()
        self.signal_list = MDList()
        scroll.add_widget(self.signal_list)
        self.main_layout.add_widget(scroll)
        screen.add_widget(self.main_layout)
        self.market_data = {}
        self.is_scanning = False
        self.archived_signals = []
        self.target_pairs = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'ADA/USDT', 'DOGE/USDT', 'XRP/USDT', 'LINK/USDT', 'AVAX/USDT', 'DOT/USDT', 'LTC/USDT']
        self.send_platform_notification("Sniper Engine Engaged", "Standalone APK Mode Active.")
        self.keep_screen_on()
        Clock.schedule_once(self.start_background_scan, 1)
        Clock.schedule_interval(self.start_background_scan, 30)
        return screen

    def keep_screen_on(self):
        if platform == 'android':
            try:
                from jnius import autoclass
                PythonActivity = autoclass('org.kivy.android.PythonActivity')
                activity = PythonActivity.mActivity
                WindowManager = autoclass('android.view.WindowManager$LayoutParams')
                def run_on_main_thread(): activity.getWindow().addFlags(WindowManager.FLAG_KEEP_SCREEN_ON)
                from android.runnable import run_on_ui_thread
                run_on_ui_thread(run_on_main_thread)()
            except: pass

    def start_background_scan(self, dt):
        if self.is_scanning: return
        current_time = time.strftime("%H:%M:%S")
        self.status_label.text = f"Hunting institutional entries ({current_time})..."
        threading.Thread(target=self.fetch_and_analyze_data, daemon=True).start()

    def fetch_and_analyze_data(self):
        self.is_scanning = True
        new_signals = []
        local_market_data = {}
        for pair in self.target_pairs:
            try:
                bars = exchange.fetch_ohlcv(pair, timeframe='15m', limit=50)
                if not bars: continue
                closes = [b[4] for b in bars]
                highs = [b[2] for b in bars]
                lows = [b[3] for b in bars]
                volumes = [b[5] for b in bars]
                
                rsi_val = calculate_rsi(closes, 14)
                upper_bb, mid_bb, lower_bb = calculate_bollinger_bands(closes, 20, 2.2)
                atr_val = calculate_atr(highs, lows, closes, 14)
                avg_volume = sum(volumes[-20:]) / 20
                current_volume = volumes[-1]
                entry_price = closes[-1]
                
                if not rsi_val or not upper_bb or not atr_val or avg_volume == 0: continue
                local_market_data[pair] = closes[-25:]
                def format_p(val): return f"{val:.5f}".rstrip('0').rstrip('.') if val < 1 else f"{val:.2f}"
                
                is_institutional_volume = current_volume > (avg_volume * 1.5)
                stop_loss_pct = (atr_val * 2.0) / entry_price
                base_leverage = max(1, min(20, int(0.012 / stop_loss_pct)))

                if rsi_val >= 74 and entry_price >= upper_bb and is_institutional_volume:
                    sl = entry_price + (atr_val * 2.0)
                    tp = entry_price - (atr_val * 5.0)
                    new_signals.append({
                        'market': 'FUTURES_SHORT', 'pair': pair, 'rsi': int(rsi_val), 'time': time.strftime("%H:%M"),
                        'entry': format_p(entry_price), 'tp': format_p(tp), 'sl': format_p(sl), 'lev': base_leverage
                    })
                elif rsi_val <= 26 and entry_price <= lower_bb and is_institutional_volume:
                    sl = entry_price - (atr_val * 2.0)
                    tp = entry_price + (atr_val * 5.0)
                    market_type = 'FUTURES_LONG' if current_volume > (avg_volume * 2.0) else 'SPOT_BUY'
                    new_signals.append({
                        'market': market_type, 'pair': pair, 'rsi': int(rsi_val), 'time': time.strftime("%H:%M"),
                        'entry': format_p(entry_price), 'tp': format_p(tp), 'sl': format_p(sl), 'lev': base_leverage
                    })
            except: pass
        Clock.schedule_once(lambda dt: self.update_ui_signals(new_signals, local_market_data), 0.1)

    def update_ui_signals(self, new_signals, market_data):
        self.market_data.update(market_data)
        for sig in new_signals:
            if not any(x['pair'] == sig['pair'] and x['entry'] == sig['entry'] for x in self.archived_signals):
                self.archived_signals.insert(0, sig)
                market_label = "[FUTURES]" if "FUTURES" in sig['market'] else "[SPOT]"
                self.send_platform_notification(f"🎯 {market_label} {sig['pair']}", f"Entry: {sig['entry']} | TP: {sig['tp']}")
        self.signal_list.clear_widgets()
        if self.archived_signals:
            for sig in self.archived_signals:
                if sig['market'] == 'FUTURES_SHORT':
                    text, sub_text, color = f"🔴 [SHORT] {sig['pair']} ({sig['time']})", f"Entry: {sig['entry']} | TP: {sig['tp']} | SL: {sig['sl']} | Leverage: {sig['lev']}x", [1, 0.3, 0.3, 1]
                elif sig['market'] == 'FUTURES_LONG':
                    text, sub_text, color = f"🟢 [LONG] {sig['pair']} ({sig['time']})", f"Entry: {sig['entry']} | TP: {sig['tp']} | SL: {sig['sl']} | Leverage: {sig['lev']}x", [0.3, 1, 0.3, 1]
                else:
                    text, sub_text, color = f"🟡 [SPOT BUY] {sig['pair']} ({sig['time']})", f"Entry: {sig['entry']} | TP: {sig['tp']} | SL: {sig['sl']}", [1, 0.9, 0.3, 1]
                item = ColoredSignalItem(text=text, secondary_text=sub_text, text_color=color)
                item.bind(on_release=lambda x, p=sig['pair']: self.update_live_chart(p))
                self.signal_list.add_widget(item)
        else:
            self.signal_list.add_widget(TwoLineListItem(text="🔍 Monitoring Markets Standalone...", secondary_text="No extreme signals yet. RSI (26/74)"))
        self.status_label.text = f"Scan Finish: {time.strftime('%H:%M:%S')} | Total Signals: {len(self.archived_signals)}"
        self.is_scanning = False

    def update_live_chart(self, pair):
        if pair in self.market_data: self.my_chart.draw_chart(self.market_data[pair], pair)

    def send_platform_notification(self, title, message):
        if notification:
            try: notification.notify(title=title, message=message, app_name="CoinEx Sniper", timeout=5)
            except: pass

if __name__ == '__main__':
    AutoSignalApp().run()