import sys
import time
import sqlite3
import psutil
from datetime import datetime
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QPushButton, QTextEdit, 
                             QMessageBox, QLineEdit, QGroupBox, QFormLayout)
from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QFont
from google import genai

# ==========================================
# Worker Thread: Real-Time Network Data
# ==========================================
class NetworkMonitorThread(QThread):
    update_signal = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self.running = True
        self.last_io = psutil.net_io_counters()

    def run(self):
        while self.running:
            current_io = psutil.net_io_counters()
            
            # Calculate bytes per second
            bytes_sent_sec = current_io.bytes_sent - self.last_io.bytes_sent
            bytes_recv_sec = current_io.bytes_recv - self.last_io.bytes_recv
            self.last_io = current_io

            data = {
                'timestamp': datetime.now().strftime("%H:%M:%S"),
                'sent_kbps': bytes_sent_sec / 1024,
                'recv_kbps': bytes_recv_sec / 1024,
                'total_sent_mb': current_io.bytes_sent / (1024 * 1024),
                'total_recv_mb': current_io.bytes_recv / (1024 * 1024)
            }
            self.update_signal.emit(data)
            time.sleep(1)  # Update tick rate: 1 second

    def stop(self):
        self.running = False
        self.wait()

# ==========================================
# Worker Thread: AI Analysis (Gemini API)
# ==========================================
class AIAnalysisThread(QThread):
    result_signal = pyqtSignal(str)
    error_signal = pyqtSignal(str)

    def __init__(self, api_key, network_log):
        super().__init__()
        self.api_key = api_key
        self.network_log = network_log

    def run(self):
        try:
            client = genai.Client(api_key=self.api_key)
            
            # Advanced Prompt Engineering for Network Optimization
            prompt = (
                "You are an advanced AI network architecture and optimization assistant. "
                "Analyze the following recent network I/O traffic log (in KB/s). "
                "Identify any anomalies, traffic spikes, bottlenecks, or potential latency issues. "
                "Provide 2-3 highly specific, actionable recommendations to improve the network cache, "
                "sequencing, packet routing efficiency, or bandwidth allocation based on this exact data pattern.\n\n"
                f"Traffic Data Context:\n{self.network_log}"
            )

            # Invoke Gemini Model
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt
            )
            self.result_signal.emit(response.text)
        except Exception as e:
            self.error_signal.emit(str(e))

# ==========================================
# Main GUI Application Window
# ==========================================
class AINetworkApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Advanced AI Network Optimizer & Monitor")
        self.setGeometry(100, 100, 850, 700)
        
        self.traffic_log = []  # Holds rolling traffic context for AI
        self.init_db()
        self.init_ui()

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # --- 1. Configuration Section (API Key) ---
        group_config = QGroupBox("System Configuration")
        config_layout = QFormLayout()
        
        self.input_api_key = QLineEdit()
        self.input_api_key.setPlaceholderText("Enter Google Gemini API Key here...")
        self.input_api_key.setEchoMode(QLineEdit.EchoMode.Password) # Masks the key for security
        self.input_api_key.setToolTip("Your key is kept securely in memory and never saved locally.")
        
        config_layout.addRow("Gemini API Key:", self.input_api_key)
        group_config.setLayout(config_layout)
        main_layout.addWidget(group_config)

        # --- 2. Real-Time Dashboard Section ---
        group_monitor = QGroupBox("Live Network Telemetry")
        monitor_layout = QVBoxLayout()
        
        self.lbl_status = QLabel("Engine Status: IDLE / STOPPED")
        self.lbl_status.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        self.lbl_status.setStyleSheet("color: #d32f2f;")  # Red
        
        self.lbl_upload = QLabel("Upload Velocity: 0.00 KB/s")
        self.lbl_download = QLabel("Download Velocity: 0.00 KB/s")
        
        monitor_layout.addWidget(self.lbl_status)
        monitor_layout.addWidget(self.lbl_upload)
        monitor_layout.addWidget(self.lbl_download)
        group_monitor.setLayout(monitor_layout)
        main_layout.addWidget(group_monitor)

        # --- 3. AI Insights Display Section ---
        group_ai = QGroupBox("Algorithmic Network Insights")
        ai_layout = QVBoxLayout()
        
        self.text_display = QTextEdit()
        self.text_display.setReadOnly(True)
        self.text_display.setFont(QFont("Consolas", 10))
        self.text_display.setPlaceholderText("Awaiting network telemetry and AI sequence initiation...")
        
        ai_layout.addWidget(self.text_display)
        group_ai.setLayout(ai_layout)
        main_layout.addWidget(group_ai)

        # --- 4. Controls Section ---
        group_controls = QGroupBox("System Controls")
        btn_layout = QHBoxLayout()
        
        self.btn_toggle_monitor = QPushButton("Initialize Network Tap")
        self.btn_toggle_monitor.clicked.connect(self.toggle_monitor)
        
        self.btn_ai_analyze = QPushButton("Execute AI Analysis")
        self.btn_ai_analyze.clicked.connect(self.run_ai_analysis)
        self.btn_ai_analyze.setEnabled(False)  # Disabled until monitor runs
        
        self.btn_save_log = QPushButton("Export Log (.txt)")
        self.btn_save_log.clicked.connect(self.save_to_log)
        
        self.btn_save_db = QPushButton("Commit to Local DB")
        self.btn_save_db.clicked.connect(self.save_to_db)

        # Styling buttons slightly
        for btn in [self.btn_toggle_monitor, self.btn_ai_analyze, self.btn_save_log, self.btn_save_db]:
            btn.setMinimumHeight(35)
            btn_layout.addWidget(btn)
            
        group_controls.setLayout(btn_layout)
        main_layout.addWidget(group_controls)

        # --- Thread Trackers ---
        self.monitor_thread = None
        self.ai_thread = None

    def init_db(self):
        """Initializes a local SQLite database to store telemetry caches and AI insights."""
        try:
            self.conn = sqlite3.connect('network_ai_cache.db')
            self.cursor = self.conn.cursor()
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS network_insights (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT,
                    ai_analysis TEXT
                )
            ''')
            self.conn.commit()
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Failed to initialize local DB: {e}")

    def toggle_monitor(self):
        if self.monitor_thread is None or not self.monitor_thread.running:
            self.monitor_thread = NetworkMonitorThread()
            self.monitor_thread.update_signal.connect(self.update_dashboard)
            self.monitor_thread.start()
            
            self.lbl_status.setText("Engine Status: RUNNING - Actively Caching Telemetry...")
            self.lbl_status.setStyleSheet("color: #2e7d32;") # Green
            self.btn_toggle_monitor.setText("Terminate Network Tap")
            self.btn_ai_analyze.setEnabled(True)
        else:
            self.monitor_thread.stop()
            self.lbl_status.setText("Engine Status: IDLE / STOPPED")
            self.lbl_status.setStyleSheet("color: #d32f2f;") # Red
            self.btn_toggle_monitor.setText("Initialize Network Tap")
            self.btn_ai_analyze.setEnabled(False)

    def update_dashboard(self, data):
        self.lbl_upload.setText(f"Upload Velocity: {data['sent_kbps']:.2f} KB/s  (Total Tx: {data['total_sent_mb']:.2f} MB)")
        self.lbl_download.setText(f"Download Velocity: {data['recv_kbps']:.2f} KB/s  (Total Rx: {data['total_recv_mb']:.2f} MB)")
        
        # Maintain a 15-second rolling cache of network transactions for the AI algorithm
        log_entry = f"[{data['timestamp']}] Tx(Up): {data['sent_kbps']:.2f} KB/s | Rx(Down): {data['recv_kbps']:.2f} KB/s"
        self.traffic_log.append(log_entry)
        if len(self.traffic_log) > 15:
            self.traffic_log.pop(0)

    def run_ai_analysis(self):
        api_key = self.input_api_key.text().strip()
        
        if not api_key:
            QMessageBox.warning(self, "Authentication Required", "Please insert your Google Gemini API key into the Configuration bar.")
            self.input_api_key.setFocus()
            return
            
        if len(self.traffic_log) < 3:
            QMessageBox.information(self, "Caching in Progress", "Please allow the monitor to gather a few more seconds of data before analyzing.")
            return

        self.text_display.append("\n" + "="*50)
        self.text_display.append("[SYSTEM] Initiating Master AI Network Analysis Sequence...")
        self.text_display.append("[SYSTEM] Transmitting packet heuristics to Gemini for latency optimization...")
        self.btn_ai_analyze.setEnabled(False)
        
        # Package the traffic log
        log_context = "\n".join(self.traffic_log)
        
        # Spin up the AI thread
        self.ai_thread = AIAnalysisThread(api_key, log_context)
        self.ai_thread.result_signal.connect(self.on_ai_success)
        self.ai_thread.error_signal.connect(self.on_ai_error)
        self.ai_thread.start()

    def on_ai_success(self, response):
        self.text_display.append("\n[AI ALGORITHM INSIGHT GENERATED]")
        self.text_display.append("-" * 50)
        self.text_display.append(response)
        self.text_display.append("=" * 50 + "\n")
        self.btn_ai_analyze.setEnabled(True)

    def on_ai_error(self, error):
        self.text_display.append(f"\n[AI ALGORITHM ERROR]: Handshake Failed. {error}")
        self.btn_ai_analyze.setEnabled(True)

    def save_to_log(self):
        """Export current text display to a local file."""
        content = self.text_display.toPlainText()
        if not content.strip():
            QMessageBox.warning(self, "Empty Buffer", "No analytical data to export.")
            return
            
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"network_master_log_{timestamp}.txt"
        try:
            with open(filename, 'w') as f:
                f.write(content)
            QMessageBox.information(self, "Export Successful", f"Telemetry log saved to {filename}")
        except Exception as e:
            QMessageBox.critical(self, "Export Failed", f"Failed to save log: {str(e)}")

    def save_to_db(self):
        """Commit the latest text content to the SQLite database."""
        content = self.text_display.toPlainText()
        if not content.strip():
            QMessageBox.warning(self, "Empty Buffer", "No analytical data to commit to the database.")
            return
            
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            self.cursor.execute("INSERT INTO network_insights (timestamp, ai_analysis) VALUES (?, ?)", 
                                (timestamp, content))
            self.conn.commit()
            QMessageBox.information(self, "Commit Successful", "Network state committed to local SQLite Master Cache.")
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Commit failed: {str(e)}")

    def closeEvent(self, event):
        """Safely wind down threads and database connections on application exit."""
        if self.monitor_thread and self.monitor_thread.running:
            self.monitor_thread.stop()
        if hasattr(self, 'conn') and self.conn:
            self.conn.close()
        event.accept()

if __name__ == '__main__':
    app = QApplication(sys.argv)
    
    # Optional: Set a modern, clean application-wide style
    app.setStyle("Fusion")
    
    window = AINetworkApp()
    window.show()
    sys.exit(app.exec())
