import tkinter as tk
from tkinter import messagebox
import subprocess
import threading
import os
import webbrowser
import time
import socket

class CommSafeLauncher:
    def __init__(self, root):
        self.root = root
        self.root.title("CommSafe Desktop Launcher")
        self.root.geometry("400x300")
        self.root.configure(bg='#0d0f1a')
        self.root.resizable(False, False)
        
        # UI Elements
        self.label = tk.Label(root, text="CommSafe", font=("Syne", 28, "bold"), fg="#e94560", bg='#0d0f1a')
        self.label.pack(pady=20)
        
        self.status_label = tk.Label(root, text="System Ready", font=("Inter", 10), fg="#8892a4", bg='#0d0f1a')
        self.status_label.pack()
        
        self.launch_btn = tk.Button(root, text="LAUNCH SERVER & APP", command=self.launch, 
                                   font=("Inter", 12, "bold"), bg="#3b82f6", fg="white", 
                                   padx=20, pady=10, border=0, cursor="hand2")
        self.launch_btn.pack(pady=30)
        
        self.footer = tk.Label(root, text="Community Safety Network v2.0", font=("Inter", 8), fg="#8892a4", bg='#0d0f1a')
        self.footer.pack(side="bottom", pady=10)

    def is_port_in_use(self, port):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            return s.connect_ex(('localhost', port)) == 0

    def launch(self):
        self.launch_btn.config(state="disabled", text="STARTING...")
        self.status_label.config(text="Checking environment...")
        
        # Kill existing if port in use
        if self.is_port_in_use(5000):
            self.status_label.config(text="Port 5000 in use. Cleaning up...")
            os.system("taskkill /f /im python.exe /fi \"windowtitle eq CommSafe Server Console*\"")
        
        threading.Thread(target=self.run_server, daemon=True).start()
        
    def run_server(self):
        try:
            self.status_label.config(text="Booting Safety Engine...")
            process = subprocess.Popen(["python", "app.py"], 
                                     creationflags=subprocess.CREATE_NEW_CONSOLE)
            
            # Wait for server to start
            for i in range(10):
                if self.is_port_in_use(5000):
                    break
                time.sleep(1)
            
            self.status_label.config(text="Server Active! Opening Browser...")
            webbrowser.open("http://127.0.0.1:5000")
            
            time.sleep(2)
            self.root.destroy()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to launch CommSafe: {str(e)}")
            self.launch_btn.config(state="normal", text="LAUNCH SERVER & APP")

if __name__ == "__main__":
    root = tk.Tk()
    app = CommSafeLauncher(root)
    root.mainloop()
