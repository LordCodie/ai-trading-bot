import tkinter as tk
from tkinter import ttk, messagebox
import json
import time
import threading
import random

from alpaca.trading.client import TradingClient
from alpaca.trading.requests import GetOrdersRequest, LimitOrderRequest
from alpaca.trading.enums import QueryOrderStatus
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockLatestTradeRequest
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

DATA_FILE = "equities.json"

key = "PKUSWFOPQXUMGAQQE5VWLL7E3S"
secret_key = "5rWKrePbaJWLAeph7Rw4p9P9J27572Yy66uDrLoGXYg4"
BASE_URL = "https://paper-api.alpaca.markets/v2"
api = TradingClient(key, secret_key, paper=True)
data_client = StockHistoricalDataClient(key, secret_key)

def fetch_mock_api(symbol):
    return {"price": 100}


def mock_chatgpt_response(message):
    return f"Mock response to: {message}"


class TradingBOTGUI:

    def __init__(self, root):
        self.root = root
        self.root.title("AI Trading Bot")
        self.equities = self.load_equities()
        self.system_running = False

        self.form_frame = tk.Frame(root)
        self.form_frame.pack(pady=10)

        # form to add a new equity to our trading bot
        self.symbol_label = tk.Label(
            self.form_frame, text="Symbol:").grid(row=0, column=0)
        self.symbol_entry = tk.Entry(self.form_frame)
        self.symbol_entry.grid(row=0, column=1)

        tk.Label(self.form_frame, text="Levels:").grid(row=0, column=2)
        self.levels_entry = tk.Entry(self.form_frame)
        self.levels_entry.grid(row=0, column=3)

        tk.Label(self.form_frame, text="Drawdown%:").grid(row=0, column=4)
        self.drawdown_entry = tk.Entry(self.form_frame)
        self.drawdown_entry.grid(row=0, column=5)

        self.add_button = tk.Button(
            self.form_frame, text="Add Equity", command=self.add_equity)
        self.add_button.grid(row=0, column=6)

        # Table to track the traded equities
        self.tree = ttk.Treeview(root, columns=(
            "symbol", "Position", "Entry Price", "Levels", "Status"), show="headings")
        for col in ["symbol", "Position", "Entry Price", "Levels", "Status"]:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=120)
            self.tree.pack(pady=10)

        # Buttons to control the bot
        self.toggle_system_button = tk.Button(
            root, text="Toggle Selected System", command=self.toggle_selected_system)
        self.toggle_system_button.pack(pady=5)

        self.remove_button = tk.Button(
            root, text="Remove Selected Equity", command=self.remove_selected_equity)
        self.remove_button.pack(pady=5)

        # AI Component
        self.ai_frame = tk.Frame(root)
        self.ai_frame.pack(pady=10)

        self.chat_input = tk.Entry(self.ai_frame, width=50)
        self.chat_input.grid(row=0, column=0, padx=5)

        self.send_button = tk.Button(
            self.ai_frame,
            text="Send",
            command=self.send_message)
        self.send_button.grid(row=0, column=1)

        self.chat_output = tk.Text(root, height=5, width=60, state=tk.DISABLED)
        self.chat_output.pack()

        # Load saved data
        self.refresh_table()

        # Auto refreshing
        self.running = True
        self.auto_update_thread = threading.Thread(
            target=self.auto_update, daemon=True)
        self.auto_update_thread.start()

    def add_equity(self):
        symbol = self.symbol_entry.get().upper()
        levels = self.levels_entry.get()
        drawdown = self.drawdown_entry.get()

        if not symbol or not levels.isdigit() or not drawdown.replace('.', '', 1).isdigit():
            messagebox.showerror("Error", "Invalid Input")
            return

        levels = int(levels)
        drawdown = float(drawdown) / 100
        entry_price = fetch_mock_api(symbol)["price"]

        level_prices = {
            i + 1: round(entry_price * (1 - drawdown * (i+1)), 2)
            for i in range(levels)
        }

        self.equities[symbol] = {
            "position": 0,
            "entry_price": entry_price,
            "levels": level_prices,
            "drawdown": drawdown,
            "status": "off"
        }

        self.save_equities()
        self.refresh_table()

    def toggle_selected_system(self):
        selected_items = self.tree.selection()
        if not selected_items:
            messagebox.showwarning("Warning", "No equity is selected")
            return

        for item in selected_items:
            symbol = self.tree.item(item)['values'][0]
            self.equities[symbol]['status'] = "On" if self.equities[symbol]['status'] == "off" else "off"

        self.save_equities()
        self.refresh_table()

    def remove_selected_equity(self):
        selected_items = self.tree.selection()
        if not selected_items:
            messagebox.showwarning("Warning", "No equity is selected")
            return

        for item in selected_items:
            symbol = self.tree.item(item)['values'][0]
            if symbol in self.equities:
                del self.equities[symbol]

        self.save_equities()
        self.refresh_table()

    def send_message(self):
        message = self.chat_input.get()
        if not message:
            return

        response = mock_chatgpt_response(message)

        self.chat_output.config(state=tk.NORMAL)
        self.chat_output.insert(tk.END, f"You: {message}\n{response}\n\n")
        self.chat_output.config(state=tk.DISABLED)
        self.chat_input.delete(0, tk.END)

    def fetch_alpaca_data(self, symbol):
        try:
            request = StockLatestTradeRequest(symbol_or_symbols=symbol)
            latest_trade = data_client.get_stock_latest_trade(request)

            return {
                "price": latest_trade[symbol].price
            }
        
        except Exception as e:
            print(f"Error: {e}")
            return {"price": -1}

    def check_existing_orders(self, symbol, price):
        try:
            request = GetOrdersRequest(
                status=QueryOrderStatus.OPEN,
                symbols=[symbol]
            )

            orders = api.get_orders(filter=request)

            for order in orders:
                if float(order.limit_price) == price:
                    return True
                    # print(order.symbol, order.limit_price)

        except Exception as e:
            # print(f"Error checking orders: {e}")
            messagebox.showerror("API Error", "Error Checking Orders {e}")
            return False
        
    def get_max_entry_price(self, symbol):
        try:
            request = GetOrdersRequest(
                status=QueryOrderStatus.CLOSED,
                limit=50
            )

            orders = api.get_orders(filter=request)

            prices = [
                float(order.filled_avg_price)
                for order in orders
                if order.filled_avg_price and order.symbol == symbol
            ]

            return max(prices) if prices else -1

        except Exception as e:
            messagebox.showerror("API Error", f"Error Fetching Orders {e}")
            return 0

    def trade_systems(self):
        for symbol, data in self.equities.items():

            if data['status'] == 'On':
                position_exists = False

                try:
                    position = self.api.get_position()
                    entry_price = self.get_max_entry_price(symbol)
                    position_exists = True

                except Exception as e:
                    order = MarketOrderRequest(
                    symbol=symbol,
                    qty=1,
                    side=OrderSide.BUY,
                    time_in_force=TimeInForce.GTC
                    )

                    self.api.submit_order(order)

                    messagebox.showinfo("Order Placed", f"Order placed for {symbol}")
                    time.sleep(2)

                    entry_price = self.get_max_entry_price(symbol)
                    print(entry_price)

                    level_prices = {
                        i+1: round(entry_price * (1-data['drawdown']*(i+1)), 2)
                        for i in range(len(data['levels']))
                        }
                    existing_levels = self.equities.get(symbol, {}).get('levels', {})
                    for level, price in level_prices.items():
                        if level not in existing_levels and -level not in existing_levels:
                            existing_levels[level] = price

                    self.equities[symbol]['entry_price'] = entry_price
                    self.equities[symbol]['levels'] = existing_levels
                    self.equities[symbol]['position'] = 1

                    for level, price in level_prices.items():
                        if level in self.equities[symbol]['levels']:
                            self.place_order(symbol, price, level)

                self.save_equities()
                self.refresh_table()
            else:
                return
            
    def place_order(self, symbol, price, level):
        if (
            -level in self.equities[symbol]['levels'] 
            or '-1' in self.equities[symbol]['level'].keys()
        ):
            return
        
        try:
            order = LimitOrderRequest(
                symbol=symbol,
                qty=1,
                side=OrderSide.BUY,
                time_in_force=TimeInForce.GTC,
                limit_price=price
            )

            self.equities[symbol]['levels'][-level] = price
            del self.equities[symbol]['levels'][level]
            print(f"Placed order for {symbol}@{price}")

        except Exception as e:
            messagebox.showerror("Order Error", f"Error placing order {e}")
            # print(f"Error placing order: {e}")

    def refresh_table(self):
        for row in self.tree.get_children():
            self.tree.delete(row)

        for symbol, data in self.equities.items():
            self.tree.insert("", "end", values=(
                symbol,
                data["position"],
                data["entry_price"],
                str(data["levels"]),
                data["status"]
            ))

    def auto_update(self):
        while self.running:
            time.sleep(5)
            self.trade_systems()

    def save_equities(self):
        with open(DATA_FILE, "w") as f:
            json.dump(self.equities, f)

    def load_equities(self):
        try:
            with open(DATA_FILE, "r") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def on_close(self):
        self.running = False
        self.save_equities()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = TradingBOTGUI(root)

    root.protocol("WM_DELETE_WINDOW", app.on_close)
    
    root.mainloop()
