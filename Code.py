#!/usr/bin/env python3

import time
import requests
import os
import re
import sqlite3
import json
import sys
import threading
from datetime import datetime
import matplotlib
matplotlib.use('Agg')

try:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.preprocessing import LabelEncoder
    import numpy as np
except ImportError:
    print("❌ Error: Modul Machine Learning belum terinstall.")
    print("👉 Jalankan: pip install scikit-learn numpy matplotlib requests")
    sys.exit(1)

LIVE_LOG_PATH = "/home/hacked/cowrie/var/log/cowrie/cowrie.log"
KAGGLE_LOG_PATH = "/home/hacked/Downloads/cowrie.json" 

BOT_TOKEN = "8311757109:AAGDB_MWyJfYD7sldpFlXSHlfnbq_5q-Ivo"
CHAT_ID = "6448840168"
MONITORING_ACTIVE = True 

SAFE_COMMANDS = ["exit", "logout", "clear", "help", "man", "info", "uptime", "w"]

ONLINE_DATASETS = [
    ("https://raw.githubusercontent.com/danielmiessler/SecLists/master/Fuzzing/command-injection-commix.txt", "Command Injection", "CRITICAL"),
    ("https://raw.githubusercontent.com/danielmiessler/SecLists/master/Fuzzing/LFI/LFI-Jhaddix.txt", "Information Gathering", "MEDIUM"),
    ("https://raw.githubusercontent.com/danielmiessler/SecLists/master/Discovery/Web-Content/common.txt", "Reconnaissance", "LOW"),
    ("https://raw.githubusercontent.com/danielmiessler/SecLists/master/Discovery/Web-Content/LinuxFileList.txt", "Privilege Escalation", "HIGH"),
    ("https://raw.githubusercontent.com/danielmiessler/SecLists/master/Web-Shells/backdoor_list.txt", "Backdoor Installation", "CRITICAL"),
    ("https://raw.githubusercontent.com/danielmiessler/SecLists/master/Fuzzing/LFI/LFI-gracefulsecurity-linux.txt", "Malware Download", "HIGH")
]

MITRE_MAPPING = {
    "Reconnaissance": "T1595 (Active Scanning)",
    "Information Gathering": "T1033 (Discovery)",
    "Privilege Escalation": "T1548 (Abuse Elevation)",
    "Backdoor Installation": "T1053 (Persistence)",
    "Malware Download": "T1105 (Ingress Tool Transfer)",
    "Command Injection": "T1059 (Cmd Interpreter)"
}

SUSPICIOUS_PATTERNS = [
    (r'nc\s+.*-e\s+|ncat\s+|netcat\s+|nc\s+\d+', "Backdoor Installation", "CRITICAL"),
    (r'python.*import\s+socket|python.*subprocess', "Backdoor Installation", "CRITICAL"),
    (r'php\s+-r.*fsockopen|perl\s+-e.*Socket', "Backdoor Installation", "CRITICAL"),
    (r'ruby\s+-e.*TCPSocket|lua\s+-e.*socket', "Backdoor Installation", "CRITICAL"),
    (r'echo.*authorized_keys|ssh-rsa', "Backdoor Installation", "HIGH"),
    (r'crontab\s+-e|rc\.local|systemctl.*enable', "Backdoor Installation", "HIGH"),
    (r'socat|telnet\s+.*sh', "Backdoor Installation", "HIGH"),
    (r'wget|curl|ftp|scp|tftp|fetch|git clone', "Malware Download", "HIGH"),
    (r'apt-get|yum|apk|dpkg|rpm|pacman', "Malware Download", "HIGH"),
    (r'tar\s+|unzip|gzip|gunzip|7z|rar|bunzip2', "Malware Download", "MEDIUM"),
    (r'make\s+|gcc\s+|g\+\+|cmake', "Malware Download", "MEDIUM"),
    (r'chmod\s+777|chmod\s+\+x', "Malware Download", "MEDIUM"), 
    (r'bash\s+-i|zsh\s+-i|sh\s+-i', "Command Injection", "CRITICAL"),
    (r'rm\s+-rf|rm\s+-f|mv\s+|dd\s+if|shred', "Command Injection", "CRITICAL"),
    (r'mkfs|fdisk|mount|umount', "Command Injection", "CRITICAL"),
    (r'\./.*\.sh|\./.*\.py|sh\s+.*\.sh', "Command Injection", "HIGH"),
    (r';|&&|\|\||`.*`|\$\(.*\)', "Command Injection", "MEDIUM"),
    (r'kill|pkill|killall', "Command Injection", "MEDIUM"),
    (r'sudo\s+|su\s+|su\s+-|doas', "Privilege Escalation", "HIGH"),
    (r'^passwd$|^passwd\s+|chage|usermod|useradd', "Privilege Escalation", "HIGH"),
    (r'sudo\s+-l|/etc/sudoers', "Privilege Escalation", "HIGH"),
    (r'chmod\s+u\+s|chmod\s+4755', "Privilege Escalation", "HIGH"),
    (r'cat\s+/etc/passwd|cat\s+/etc/shadow|grep.*passwd', "Information Gathering", "MEDIUM"),
    (r'cat\s+/etc/.*release|cat\s+/proc/cpuinfo', "Information Gathering", "MEDIUM"),
    (r'netstat|ss\s+-|lsof\s+-i|arp\s+-a|route|ip\s+addr', "Information Gathering", "MEDIUM"),
    (r'ps\s+aux|top\s+|htop|lastlog|w\s+|finger', "Information Gathering", "MEDIUM"),
    (r'uname\s+-a|lscpu|lsblk|free\s+-m|df\s+-h', "Information Gathering", "MEDIUM"),
    (r'ls\s+|pwd|dir|tree|find|locate|which|whereis', "Reconnaissance", "LOW"),
    (r'whoami|id|groups', "Reconnaissance", "LOW"),
    (r'ping|traceroute|nslookup|dig|host', "Reconnaissance", "LOW"),
    (r'ssh\s+|rlogin|ftp\s+', "Reconnaissance", "HIGH")
]

class TelegramBot:
    def __init__(self, token, chat_id):
        self.api_url = f"https://api.telegram.org/bot{token}"
        self.chat_id = str(chat_id)
        self.offset = 0
        self.check_connection()

    def check_connection(self):
        try:
            r = requests.get(f"{self.api_url}/getMe", timeout=5)
            if r.status_code == 200:
                print(f"✅ [Telegram] Connected: {r.json()['result']['username']}")
                self.send_message("🎮 **SYSTEM ONLINE**")
        except:
            pass

    def send_message(self, text):
        try:
            requests.post(f"{self.api_url}/sendMessage", 
                         json={"chat_id": self.chat_id, "text": text, "parse_mode": "Markdown"}, 
                         timeout=5)
        except: pass

    def send_alert(self, attack_type, level, ip, cmd):
        global MONITORING_ACTIVE
        if not MONITORING_ACTIVE: return
        
        mitre_code = MITRE_MAPPING.get(attack_type, "Unknown")
        
        msg = (
            f"🚨 **ANOMALY DETECTED**\n"
            f"Type: {attack_type} ({level})\n"
            f"MITRE: `{mitre_code}`\n"
            f"IP: `{ip}` \n"
            f"Cmd: `{cmd}`"
        )
        
        try:
            requests.post(f"{self.api_url}/sendMessage", 
                         json={"chat_id": self.chat_id, "text": msg, "parse_mode": "Markdown"}, 
                         timeout=5)
        except: pass

    def listen_for_commands(self):
        global MONITORING_ACTIVE
        while True:
            try:
                resp = requests.get(f"{self.api_url}/getUpdates?offset={self.offset}&timeout=10", timeout=15)
                if resp.status_code == 200:
                    for result in resp.json().get("result", []):
                        self.offset = result["update_id"] + 1
                        text = result.get("message", {}).get("text", "").lower().strip()
                        sender = str(result.get("message", {}).get("from", {}).get("id", ""))
                        if sender != self.chat_id: continue

                        if text == "/stop":
                            MONITORING_ACTIVE = False
                            print("\n🛑 PAUSED by User.")
                            self.send_message("🛑 **PAUSED**")
                        elif text == "/start":
                            MONITORING_ACTIVE = True
                            print("\n▶️ RESUMED by User.")
                            self.send_message("▶️ **RESUMED**")
                        elif text == "/status":
                            st = "🟢 RUNNING" if MONITORING_ACTIVE else "🔴 PAUSED"
                            self.send_message(f"📊 Status: {st}\nMode: No-IP Notification")
            except: time.sleep(5)

class SecurityAI:
    def __init__(self):
        self.vectorizer = TfidfVectorizer(max_features=2000, ngram_range=(1, 2))
        self.label_encoder = LabelEncoder()
        self.model = RandomForestClassifier(n_estimators=25, max_depth=20, random_state=42, n_jobs=-1)
        self._train_model()

    def _get_label_from_regex(self, command):
        cmd = command.lower()
        for pattern, label, _ in SUSPICIOUS_PATTERNS:
            if re.search(pattern, cmd):
                return label
        return "Normal"

    def _fetch_online_datasets(self):
        online_X, online_y = [], []
        for url, label, _ in ONLINE_DATASETS:
            try:
                response = requests.get(url, timeout=10)
                if response.status_code == 200:
                    lines = response.text.splitlines()[:2000] 
                    for line in lines:
                        if len(line.strip()) > 2:
                            online_X.append(line.strip())
                            online_y.append(label)
            except Exception:
                pass
        return online_X, online_y

    def _train_model(self):
        X_train, y_train = self._fetch_online_datasets()

        if os.path.exists(KAGGLE_LOG_PATH):
            count = 0
            try:
                with open(KAGGLE_LOG_PATH, 'r', encoding='utf-8', errors='ignore') as f:
                    for line in f:
                        if count >= 300000: break
                        try:
                            entry = json.loads(line)
                            if entry.get("eventid") == "cowrie.command.input":
                                cmd = entry.get("input")
                                if cmd and len(cmd) > 2:
                                    label = self._get_label_from_regex(cmd)
                                    X_train.append(cmd)
                                    y_train.append(label)
                                    count += 1
                        except json.JSONDecodeError: continue 
            except Exception:
                pass
        else:
            X_train.extend(["rm -rf", "wget http"])
            y_train.extend(["Command Injection", "Malware Download"])

        try:
            self.vectorizer.fit(X_train)
            X_vec = self.vectorizer.transform(X_train).toarray()
            y_vec = self.label_encoder.fit_transform(y_train)
            self.model.fit(X_vec, y_vec)
        except MemoryError:
            sys.exit(1)

    def predict(self, command):
        cmd_clean = command.strip()
        
        if len(cmd_clean) < 2 and cmd_clean not in [";", "|", ">", "$"]:
            return "Normal", 1.0, "INFO"

        if not command or cmd_clean in SAFE_COMMANDS: 
            return "Normal", 1.0, "INFO"
            
        for pattern, label, level in SUSPICIOUS_PATTERNS:
            if re.search(pattern, command.lower()):
                return label, 1.0, level

        try:
            vec = self.vectorizer.transform([command]).toarray()
            pred_idx = self.model.predict(vec)[0]
            label = self.label_encoder.inverse_transform([pred_idx])[0]
            
            if label == "Normal" or label not in MITRE_MAPPING: 
                return "Reconnaissance", 0.5, "LOW" 
            
            level = "MEDIUM"
            if "Injection" in label or "Backdoor" in label: level = "CRITICAL"
            elif "Malware" in label or "Escalation" in label: level = "HIGH"
            elif "Reconnaissance" in label: level = "LOW"
            return label, 0.9, level
        except:
            return "Reconnaissance", 0.0, "LOW"

class HoneypotMonitor:
    def __init__(self):
        self.bot = TelegramBot(BOT_TOKEN, CHAT_ID)
        self.ai = SecurityAI()
        self.conn = sqlite3.connect('honeypot_final.db', check_same_thread=False)
        self.cursor = self.conn.cursor()
        self.cursor.execute('CREATE TABLE IF NOT EXISTS attacks (timestamp TEXT, ip TEXT, type TEXT, command TEXT, confidence REAL)')
        self.conn.commit()
        threading.Thread(target=self.bot.listen_for_commands, daemon=True).start()

    def log_to_db(self, ip, type, cmd, conf):
        try:
            self.cursor.execute("INSERT INTO attacks VALUES (?,?,?,?,?)", (datetime.now().isoformat(), ip, type, cmd, conf))
            self.conn.commit()
        except: pass

    def start_monitoring(self):
        if not os.path.exists(LIVE_LOG_PATH):
            print(f"❌ Log Error: {LIVE_LOG_PATH}")
            return
        
        print(f"🚀 [Monitor] Watching: {LIVE_LOG_PATH}")
        print("⌨️  Control via Telegram is ACTIVE.")
        
        try:
            with open(LIVE_LOG_PATH, 'r', encoding='utf-8', errors='ignore') as f:
                f.seek(0, 2)
                while True:
                    if not MONITORING_ACTIVE: 
                        time.sleep(1)
                        continue
                    line = f.readline()
                    if not line:
                        time.sleep(0.5)
                        continue
                    ip_match = re.search(r'(\d+\.\d+\.\d+\.\d+)', line)
                    ip = ip_match.group(1) if ip_match else "Unknown"
                    if "CMD:" in line:
                        cmd_match = re.search(r'CMD: (.*)', line)
                        if cmd_match:
                            cmd = cmd_match.group(1).strip()
                            attack_type, conf, level = self.ai.predict(cmd)
                            
                            if attack_type not in ["Normal", "Unknown"]:
                                ts = datetime.now().strftime('%H:%M:%S')
                                print(f"[{ts}] [{attack_type}] {ip} : {cmd}")
                                self.log_to_db(ip, attack_type, cmd, conf)
                                self.bot.send_alert(attack_type, level, ip, cmd)
        except KeyboardInterrupt: print("\n🛑 Stopped.")

if __name__ == "__main__":
    app = HoneypotMonitor()
    app.start_monitoring()
