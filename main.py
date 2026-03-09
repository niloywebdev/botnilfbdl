import yt_dlp
import customtkinter as ctk
from tkinter import filedialog
from PIL import Image
import os
import threading
import time
import random
import json
import sys
import subprocess
import re
import undetected_chromedriver as uc

# --- Persistent Settings ---
CONFIG_FILE = "config.json"

def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r") as f:
            try: return json.load(f)
            except: pass
    return {"download_path": os.path.join(os.path.expanduser("~"), "Downloads")}

def save_config(config):
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f)

def get_chrome_major_version():
    try:
        cmd = 'reg query "HKEY_CURRENT_USER\\Software\\Google\\Chrome\\BLBeacon" /v version'
        output = subprocess.getoutput(cmd)
        version_match = re.search(r"REG_SZ\s+([\d\.]+)", output)
        if version_match:
            return int(version_match.group(1).split('.')[0])
    except: pass
    return None

config = load_config()

# --- Appearance ---
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class LogRedirector:
    def __init__(self, text_widget):
        self.text_widget = text_widget

    def write(self, str):
        if str.strip():
            timestamp = time.strftime("[%H:%M:%S] ")
            self.text_widget.configure(state="normal")
            self.text_widget.insert("end", f"{timestamp}{str}\n")
            self.text_widget.see("end")
            self.text_widget.configure(state="disabled")

    def flush(self): pass

class SuccessDialog(ctk.CTkToplevel):
    def __init__(self, master, title, message):
        super().__init__(master)
        self.title("Notification")
        self.geometry("400x200")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        
        # Center on parent
        self.update_idletasks()
        x = master.winfo_x() + (master.winfo_width() // 2) - 200
        y = master.winfo_y() + (master.winfo_height() // 2) - 100
        self.geometry(f"+{x}+{y}")

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        frame = ctk.CTkFrame(self, corner_radius=10)
        frame.grid(row=0, column=0, sticky="nsew", padx=20, pady=20)
        frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(frame, text=title, font=ctk.CTkFont(size=18, weight="bold"), text_color="#2FA572").pack(pady=(20, 10))
        ctk.CTkLabel(frame, text=message, font=ctk.CTkFont(size=13)).pack(pady=10)
        
        ctk.CTkButton(frame, text="Dismiss", width=120, height=35, command=self.destroy).pack(pady=(10, 20))

class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Botnil Fb Dl")
        self.geometry("1000x650")
        
        try:
            if os.path.exists("botnillogo.ico"):
                self.iconbitmap("botnillogo.ico")
        except: pass

        self.is_downloading = False
        self.total_links = 0
        self.completed_links = 0
        self.failed_links = 0
        self.login_driver = None

        self.setup_ui()
        self.check_login_status()

    def setup_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar
        self.sidebar_frame = ctk.CTkFrame(self, width=200, corner_radius=0, fg_color="#1A1A1A")
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(5, weight=1)

        try:
            logo_path = "botnillogo.png"
            if os.path.exists(logo_path):
                raw_img = Image.open(logo_path)
                self.logo_img = ctk.CTkImage(light_image=raw_img, dark_image=raw_img, size=(120, 120))
                ctk.CTkLabel(self.sidebar_frame, text="", image=self.logo_img).grid(row=0, column=0, padx=20, pady=(30, 20))
            else:
                ctk.CTkLabel(self.sidebar_frame, text="Botnil Fb Dl", font=ctk.CTkFont(size=22, weight="bold")).grid(row=0, column=0, padx=20, pady=30)
        except:
            ctk.CTkLabel(self.sidebar_frame, text="Botnil Fb Dl", font=ctk.CTkFont(size=22, weight="bold")).grid(row=0, column=0, padx=20, pady=30)

        nav_opts = {"height": 45, "corner_radius": 8, "font": ctk.CTkFont(size=14)}
        grid_opts = {"padx": 20, "pady": 10, "sticky": "ew"}
        
        self.nav_download = ctk.CTkButton(self.sidebar_frame, text="Download Hub", command=lambda: self.select_frame("download"), **nav_opts)
        self.nav_download.grid(row=1, column=0, **grid_opts)
        
        self.nav_logs = ctk.CTkButton(self.sidebar_frame, text="Activity Logs", command=lambda: self.select_frame("logs"), **nav_opts)
        self.nav_logs.grid(row=2, column=0, **grid_opts)
        
        self.nav_settings = ctk.CTkButton(self.sidebar_frame, text="Settings", command=lambda: self.select_frame("settings"), **nav_opts)
        self.nav_settings.grid(row=3, column=0, **grid_opts)

        self.status_lbl = ctk.CTkLabel(self.sidebar_frame, text="", font=ctk.CTkFont(size=12))
        self.status_lbl.grid(row=5, column=0, padx=20, pady=40, sticky="s")

        # Main Layout
        self.content_frame = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.content_frame.grid(row=0, column=1, sticky="nsew", padx=40, pady=40)
        self.content_frame.grid_columnconfigure(0, weight=1)

        # 1. Download Tab
        self.download_view = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        self.download_view.grid_columnconfigure(0, weight=1)

        self.stats_bar = ctk.CTkFrame(self.download_view, fg_color="#262626", height=70, corner_radius=12)
        self.stats_bar.grid(row=0, column=0, sticky="ew", pady=(0, 25))
        self.stats_bar.grid_columnconfigure((0, 1, 2), weight=1)

        s_font = ctk.CTkFont(size=14, weight="bold")
        self.total_lbl = ctk.CTkLabel(self.stats_bar, text="TOTAL: 0", font=s_font)
        self.total_lbl.grid(row=0, column=0, pady=20)
        self.done_lbl = ctk.CTkLabel(self.stats_bar, text="DONE: 0", font=s_font, text_color="#2FA572")
        self.done_lbl.grid(row=0, column=1, pady=20)
        self.left_lbl = ctk.CTkLabel(self.stats_bar, text="LEFT: 0", font=s_font, text_color="#3B8ED0")
        self.left_lbl.grid(row=0, column=2, pady=20)

        self.url_area = ctk.CTkTextbox(self.download_view, height=330, border_width=1, corner_radius=10, font=ctk.CTkFont(size=14))
        self.url_area.grid(row=1, column=0, sticky="nsew")
        self.url_area.insert("1.0", "Paste your Facebook URLs here...")

        self.btn_run = ctk.CTkButton(self.download_view, text="INITIATE DOWNLOADS", height=55, width=320, 
                                     font=ctk.CTkFont(size=16, weight="bold"), corner_radius=10,
                                     command=self.execute_engine)
        self.btn_run.grid(row=2, column=0, pady=30)

        # 2. Logs Tab
        self.logs_view = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        self.logs_view.grid_columnconfigure(0, weight=1)
        self.logs_view.grid_rowconfigure(1, weight=1)

        l_head = ctk.CTkFrame(self.logs_view, fg_color="transparent")
        l_head.grid(row=0, column=0, sticky="ew", pady=(0, 15))
        l_head.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(l_head, text="Real-time Execution Logs", font=ctk.CTkFont(size=20, weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(l_head, text="Clear Window", width=120, height=35, fg_color="#333", hover_color="#444", command=self.wipe_logs).grid(row=0, column=1)

        self.log_box = ctk.CTkTextbox(self.logs_view, border_width=1, corner_radius=10, font=ctk.CTkFont(family="Consolas", size=12))
        self.log_box.grid(row=1, column=0, sticky="nsew")
        self.log_box.configure(state="disabled")

        # 3. Settings Tab
        self.settings_view = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        self.settings_view.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self.settings_view, text="Botnil Fb Dl Settings", font=ctk.CTkFont(size=22, weight="bold")).grid(row=0, column=0, pady=(0, 40))

        s_panel = ctk.CTkFrame(self.settings_view, fg_color="#262626", corner_radius=12)
        s_panel.grid(row=1, column=0, sticky="ew", padx=30)
        
        self.path_info = ctk.CTkLabel(s_panel, text=f"Active Path: {config['download_path']}", font=ctk.CTkFont(size=14))
        self.path_info.pack(pady=(30, 15))
        
        # Symmetrical Layout for Buttons
        btn_f = ctk.CTkFrame(s_panel, fg_color="transparent")
        btn_f.pack(pady=(0, 30))
        
        b_st = {"width": 200, "height": 45, "corner_radius": 8, "font": ctk.CTkFont(size=13, weight="bold")}
        self.btn_path = ctk.CTkButton(btn_f, text="Change Folder", command=self.update_path, **b_st)
        self.btn_path.grid(row=0, column=0, padx=10)
        
        self.btn_auth = ctk.CTkButton(btn_f, text="Login to Facebook", command=self.handle_auth, **b_st)
        self.btn_auth.grid(row=0, column=1, padx=10)

        # Output Capture
        sys.stdout = LogRedirector(self.log_box)
        sys.stderr = LogRedirector(self.log_box)
        self.select_frame("download")

    def select_frame(self, name):
        views = {"download": (self.download_view, self.nav_download),
                 "logs": (self.logs_view, self.nav_logs),
                 "settings": (self.settings_view, self.nav_settings)}
        for k, (v, b) in views.items():
            if k == name:
                v.grid(row=0, column=0, sticky="nsew")
                b.configure(fg_color=["#3B8ED0", "#1F6AA5"])
            else:
                v.grid_forget()
                b.configure(fg_color="transparent")

    def wipe_logs(self):
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def check_login_status(self):
        active = os.path.exists("cookies.txt") or os.path.exists("fb_profile")
        self.status_lbl.configure(text="SECURE SESSION: ACTIVE ✅" if active else "OFFLINE: AUTH REQUIRED ❌", 
                                  text_color="#2FA572" if active else "#E74C3C")

    def update_path(self):
        p = filedialog.askdirectory()
        if p:
            config["download_path"] = p
            save_config(config)
            self.path_info.configure(text=f"Active Path: {p}")

    def handle_auth(self):
        if self.login_driver: self.commit_session()
        else: self.trigger_login()

    def trigger_login(self):
        def task():
            try:
                print("[System] Opening encrypted communication channel...")
                v = get_chrome_major_version()
                o = uc.ChromeOptions()
                p = os.path.join(os.getcwd(), "fb_profile")
                o.add_argument(f"--user-data-dir={p}")
                self.login_driver = uc.Chrome(options=o, use_subprocess=True, version_main=v)
                self.login_driver.get("https://www.facebook.com")
                self.after(0, lambda: self.btn_auth.configure(text="Store & Close Session", fg_color="#2FA572"))
            except Exception as e:
                print(f"[Error] Auth failed: {str(e)}")
                self.login_driver = None
        threading.Thread(target=task, daemon=True).start()

    def commit_session(self):
        try:
            c = self.login_driver.get_cookies()
            with open("cookies.txt", "w") as f:
                f.write("# Netscape HTTP Cookie File\n")
                for item in c:
                    f.write(f"{item['domain']}\t{'TRUE' if item['domain'].startswith('.') else 'FALSE'}\t{item['path']}\t{'TRUE' if item['secure'] else 'FALSE'}\t{int(item.get('expiry', 0))}\t{item['name']}\t{item['value']}\n")
            print("[System] Session tokens cached.")
            self.login_driver.quit()
        except Exception as e: print(f"[Error] Sync failed: {str(e)}")
        finally:
            self.login_driver = None
            self.btn_auth.configure(text="Login to Facebook", fg_color=["#3B8ED0", "#1F6AA5"])
            self.check_login_status()

    def execute_engine(self):
        if self.is_downloading: return
        raw = self.url_area.get("1.0", "end-1c").split("\n")
        links = [l.strip() for l in raw if l.strip() and "Paste" not in l]
        if not links: return
        self.total_links = len(links)
        self.completed_links = self.failed_links = 0
        self.sync_stats()
        threading.Thread(target=self.run_worker, args=(links,), daemon=True).start()

    def sync_stats(self):
        self.total_lbl.configure(text=f"TOTAL: {self.total_links}")
        self.done_lbl.configure(text=f"DONE: {self.completed_links}")
        self.left_lbl.configure(text=f"LEFT: {self.total_links - self.completed_links}")

    def run_worker(self, links):
        self.is_downloading = True
        self.btn_run.configure(state="disabled", text="PROCESSING...")
        
        o = {'outtmpl': f'{config["download_path"]}/%(title)s [%(id)s].%(ext)s', 'no_warnings': True}
        if os.path.exists("cookies.txt"): o['cookiefile'] = "cookies.txt"
        
        for i, url in enumerate(links):
            try:
                print(f"--- Task {i+1} of {self.total_links} ---")
                print(f"URL: {url}")
                with yt_dlp.YoutubeDL(o) as ydl:
                    info = ydl.extract_info(url, download=True)
                    print(f"SUCCESS: {info.get('title', 'Video')[:50]}...")
                    time.sleep(random.uniform(2, 5))
                self.completed_links += 1
            except Exception as e:
                self.failed_links += 1
                print(f"FAILURE: {str(e)}")
            self.after(0, self.sync_stats)
            self.after(0, lambda: self.url_area.delete("1.0", "2.0"))
            print("-" * 35)

        self.is_downloading = False
        self.btn_run.configure(state="normal", text="INITIATE DOWNLOADS")
        self.after(0, lambda: SuccessDialog(self, "Queue Complete", f"Finished {self.completed_links} tasks.\nErrors: {self.failed_links}"))

if __name__ == "__main__":
    app = App()
    app.mainloop()