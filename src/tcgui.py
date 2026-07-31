import os
import sys
import time
import threading
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import pandas as pd
from uiautomator import device

# Attempt to import your test dependencies; handle gracefully if not present
try:
    from AutomatedTestCases import testcase
    from DMAutomatedTest.DMTestCases import *
    from DMAutomatedTest.DMHelper import DMConstants
except ImportError:
    # Dummy fallback path if modules are missing during initial GUI testing
    class DMConstants:
        EXECUTION_LOGS = "./logs"


# ==========================================
# CUSTOM LOGGER FOR DUAL-STREAMING TO GUI
# ==========================================
class GuiLogger(object):
    """Writes standard output both to log file and seamlessly to our Tkinter Text Box."""
    def __init__(self, file_path, filename, text_widget=None):
        self.terminal = sys.stdout
        self.text_widget = text_widget
        if not os.path.isdir(file_path):
            os.makedirs(file_path, exist_ok=True)
        file_path = os.path.abspath(os.path.join(file_path, filename))
        self.log = open(file_path, "a", encoding='utf8')

    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)
        self.log.flush()
        
        # Safely insert message into Tkinter text box from any thread
        if self.text_widget:
            self.text_widget.after(0, self._append_text, message)

    def _append_text(self, message):
        self.text_widget.configure(state='normal')
        self.text_widget.insert(tk.END, message)
        self.text_widget.see(tk.END)
        self.text_widget.configure(state='disabled')

    def flush(self):
        self.log.flush()
        self.terminal.flush()


# ==========================================
# YOUR TEST RUNNER LOGIC
# ==========================================
class TestRunner:
    script_mapping = {
        'SANITY': 'TestCases_DMSANITY',
        'CTR': 'TestCases_DMCTR',
        'FRM': 'TestCases_DMFRM',
        'GGP_S': 'TestCases_DMGGP_S',
        'GGP_F': 'TestCases_DMGGP_F',
        'GPN': 'TestCases_DMGPN',
        'PDT': 'TestCases_DMPDT',
        'PFD': 'TestCases_DMPFD',
        'TSK': 'TestCases_DMTSK',
        'SHP': 'TestCases_DMSHP',
        'PRODUCT': 'TestCases_DMPRODUCT',
        'APD': 'TestCases_DMTSK',
        'OPT': 'TestCases_DMOPT',
        'AIR_CART_AFTER_SANITY': 'TestCases_DMAIRCART_AFTER_SANITY',
        'SST': 'TestCases_DMSystem_SANITY',
        'DFT': 'TestCases_DMDEFECTS',
        'STRESS': 'TestCases_DMApplication_STRESS',
        'AGDNA': 'TestCases_DMAGDNA'
    }

    def __init__(self, test_suite_excel: str, log_widget=None):
        self.test_suite_excel = os.path.abspath(test_suite_excel)
        self.log_widget = log_widget
        self.build_details_columns = ['Build Key', 'Value']
        self.module_details_columns = ['Script Name', 'Execute']
        self.script_path = os.path.abspath(os.path.dirname(__file__))
        self.passed = 0
        self.failed = 0
        self.total = 0
        self.not_found = 0

    def get_build_number(self):
        try:
            os.system('adb shell input tap 990 45')
            device(resourceId='com.cnh.android.cardmanager:id/tab_menu_1').click()
            system_build = device(resourceId='com.cnh.android.cardmanager:id/card_description')
            if system_build.exists:
                return system_build.info['text']
        except Exception as e:
            print(f"[TestRunner] > Warning: Could not fetch ADB build number -> {str(e)}")
            return None

    def extract_data_excel(self) -> tuple:
        print("[TestRunner] > Reading Excel file")
        excel_raw_data = pd.read_excel(self.test_suite_excel, sheet_name='Modules', engine='openpyxl').fillna('NA')
        separate_config_table_index = list(excel_raw_data['Details']).index('Script Name')

        build_details = excel_raw_data.iloc[0:separate_config_table_index - 1, :2]
        module_details = excel_raw_data.iloc[(separate_config_table_index - 1) + 2:, :2]

        build_details.columns = self.build_details_columns
        module_details.columns = self.module_details_columns

        build_details = build_details.to_dict(orient='records')
        module_details = module_details.to_dict(orient='records')
        print("[TestRunner] > Fetch Details from Excel file")
        return build_details, module_details

    def get_test_cases(self, test_module: str, is_selected: bool = True) -> list:
        print(f"[TestRunner] > Reading Test Cases for Module : {test_module}")
        selected_test_cases_data = pd.read_excel(self.test_suite_excel, sheet_name=test_module)
        if is_selected:
            script_filter = selected_test_cases_data.loc[selected_test_cases_data['Execute'] == "YES"]
        else:
            script_filter = selected_test_cases_data
        
        return script_filter['Test Case Name'].tolist()

    def start_execution(self) -> bool:
        start_time = time.time()
        try:
            build_details, module_details = self.extract_data_excel()
            build_number = self.get_build_number()
            if build_number is None:
                build_number = build_details[0]['Value']
            print(f'[TestRunner] > Software Build [{build_number}]')
            tester_name = build_details[1]['Value']
            execution_log_time = datetime.now().strftime('%y-%m-%d-%H-%M')
            
            # Direct logging to both File and GUI
            sys.stdout = GuiLogger(
                file_path=DMConstants.EXECUTION_LOGS,
                filename=f'{execution_log_time}_stdout_logs.txt',
                text_widget=self.log_widget
            )

            for item in module_details:
                script_name = item['Script Name']
                execution_type = item['Execute']
                if str(execution_type).lower() == 'none':
                    continue
                test_module = self.script_mapping.get(script_name, None)
                if test_module is not None:
                    test_list = []
                    if str(execution_type).lower() == 'selective':
                        test_list = self.get_test_cases(script_name)
                    elif str(execution_type).lower() == 'all':
                        test_list = self.get_test_cases(script_name, is_selected=False)
                    
                    print(f'[TestRunner] > Test Cases Found {test_module} : {len(test_list)}')
                    logger = testcase.logger(tester_name, build_number, test_module)
                    module_start_time = time.time()
                    
                    for test_id in test_list:
                        print(f' {test_id} '.center(100, '#'))
                        try:
                            self.total += 1
                            testcase_selected = eval(f'{test_module}.{test_id}()')
                            print(f'[TestRunner] > Test case Running {test_module}::{test_id}')
                            logger.start_logging_new_run(start_time=module_start_time, run_number=0, test_case_name=test_id)
                            status = testcase.testcase_runner(testcase_selected, run_num=0, given_logger=logger)
                            
                            if status:
                                self.passed += 1
                                capture_logs = False
                            else:
                                self.failed += 1
                                capture_logs = True
                            
                            logger.end_current_run_logging(run_number=0, test_case_name=test_id, capture_logs=capture_logs)
                        except (NameError, AttributeError) as not_found:
                            print(f'[TestRunner] > Test Case not found : {str(not_found)}')
                            self.not_found += 1
                        except Exception as E:
                            self.failed += 1
                            print(f'[TestRunner] > Test case Failed : {str(E)}')
                            logger.end_current_run_logging(run_number=0, test_case_name=test_id, capture_logs=True)
                else:
                    print(f'[TestRunner] > Module Not Found : {test_module}')
            
            os.system('adb kill-server')
            print('[TestRunner] > Creating HTML Report...')
            logger.fs_fancy_report("DM")
            print('[TestRunner] > Successfully created HTML Report')
            print(' Execution Status '.center(100, '='))
            print(f' Total: {self.total} | Passed: {self.passed} | Failed: {self.failed} | Skipped: {self.not_found} '.center(100, '='))
            end_time = time.strftime('%H Hours, %M Min, %S Sec', time.gmtime(time.time() - start_time))
            print(f' Total Execution Time : {end_time} '.center(100, '='))
            return True
        except Exception as general_err:
            print(f"[TestRunner] > Fatal Error during execution: {str(general_err)}")
            return False


# ==========================================
# PROFESSIONAL TKINTER GUI APPLICATION
# ==========================================
class AutomatedTestRunnerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Automated Test Runner Professional")
        self.root.geometry("850x650")
        self.root.minsize(700, 500)
        self.file_path = None

        # Style Configurations
        self.style = ttk.Style()
        self.style.theme_use('clam')
        self._configure_styles()

        self._build_header()
        self._build_upload_section()
        self._build_log_console()
        self._build_footer()

    def _configure_styles(self):
        # Color Palette
        primary = "#1a365d"     # Deep Navy
        secondary = "#2b6cb0"   # Steel Blue
        background = "#f7fafc"  # Soft Off-White
        text_color = "#2d3748"
        
        self.root.configure(bg=background)

        # Style rules
        self.style.configure('TFrame', background=background)
        self.style.configure('Header.TFrame', background=primary)
        self.style.configure('TLabel', background=background, foreground=text_color, font=("Segoe UI", 10))
        
        self.style.configure('Title.TLabel', background=primary, foreground="white", font=("Segoe UI", 16, "bold"))
        self.style.configure('Subtitle.TLabel', background=primary, foreground="#e2e8f0", font=("Segoe UI", 11))
        
        self.style.configure('Action.TButton', font=("Segoe UI", 10, "bold"), padding=6)
        self.style.map('Action.TButton',
            background=[('active', secondary), ('!disabled', primary)],
            foreground=[('!disabled', 'white')]
        )

        self.style.configure('Execute.TButton', font=("Segoe UI", 10, "bold"), padding=6)
        self.style.map('Execute.TButton',
            background=[('active', '#2f855a'), ('!disabled', '#38a169'), ('disabled', '#cbd5e0')],
            foreground=[('!disabled', 'white'), ('disabled', '#718096')]
        )

    def _build_header(self):
        header_frame = ttk.Frame(self.root, style='Header.TFrame', padding="15 15 15 15")
        header_frame.pack(side=tk.TOP, fill=tk.X)

        # Header titles
        title_label = ttk.Label(header_frame, text="CNH Industrial Automation", style="Title.TLabel")
        title_label.pack(anchor=tk.W)

        subtitle_label = ttk.Label(header_frame, text="DM Automated Regression & Sanity Execution Suite", style="Subtitle.TLabel")
        subtitle_label.pack(anchor=tk.W, pady=(2, 0))

        # LOGO PROVISION: Right-aligned logo space
        self.logo_label = ttk.Label(header_frame, text="[ LOGO PROVISION ]", style="Subtitle.TLabel")
        self.logo_label.place(relx=0.98, rely=0.5, anchor=tk.E)
        # Uncomment and point to your icon file:
        # try:
        #     img = tk.PhotoImage(file='company_logo.png')
        #     self.logo_label.config(image=img, text="")
        #     self.logo_label.image = img
        # except Exception:
        #     pass

    def _build_upload_section(self):
        control_frame = ttk.LabelFrame(self.root, text=" Test Configuration & Execution Controls ", padding="15 15 15 15")
        control_frame.pack(side=tk.TOP, fill=tk.X, padx=20, pady=15)

        # File selection feedback display
        self.file_entry = ttk.Entry(control_frame, font=("Segoe UI", 10), state='readonly')
        self.file_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

        # Upload Button
        self.btn_upload = ttk.Button(
            control_frame,
            text="📁  Upload Excel (.xlsx)",
            style='Action.TButton',
            command=self.upload_file
        )
        self.btn_upload.pack(side=tk.LEFT, padx=(0, 10))

        # Execute Button (Disabled by Default)
        self.btn_execute = ttk.Button(
            control_frame,
            text="▶  Execute Tests",
            style='Execute.TButton',
            state=tk.DISABLED,
            command=self.trigger_execution
        )
        self.btn_execute.pack(side=tk.LEFT)

    def _build_log_console(self):
        console_frame = ttk.LabelFrame(self.root, text=" Live Execution Console Logs ", padding="10 10 10 10")
        console_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=20, pady=(0, 15))

        self.log_text = tk.Text(
            console_frame,
            bg="#1a202c",
            fg="#a0aec0",
            insertbackground="white",
            font=("Consolas", 10),
            state=tk.DISABLED,
            wrap=tk.WORD
        )
        scrollbar = ttk.Scrollbar(console_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)

        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _build_footer(self):
        footer_frame = ttk.Frame(self.root, padding="10 20 10 20")
        footer_frame.pack(side=tk.BOTTOM, fill=tk.X)

        # Left-aligned tool/company signature
        footer_text = ttk.Label(
            footer_frame,
            text="© 2026 CNH Industrial — Internal Test Automation Framework v2.4",
            font=("Segoe UI", 9)
        )
        footer_text.pack(side=tk.LEFT)

        # Right-aligned Exit Button
        btn_close = ttk.Button(
            footer_frame,
            text="Exit Application",
            style="Action.TButton",
            command=self.root.destroy
        )
        btn_close.pack(side=tk.RIGHT)

    def upload_file(self):
        selected_file = filedialog.askopenfilename(
            title="Select Test Suite Configuration",
            filetypes=[("Excel Files", "*.xlsx"), ("All Files", "*.*")]
        )
        if selected_file:
            self.file_path = selected_file
            
            # Display readable filename
            self.file_entry.configure(state='normal')
            self.file_entry.delete(0, tk.END)
            self.file_entry.insert(0, self.file_path)
            self.file_entry.configure(state='readonly')
            
            # Enable execute button
            self.btn_execute.configure(state=tk.NORMAL)
            
            # Success notification popup
            messagebox.showinfo("Upload Successful", "The Excel file was uploaded successfully.\nYou may now click 'Execute Tests'.")

    def trigger_execution(self):
        if not self.file_path:
            messagebox.showwarning("Warning", "Please upload a valid TestSuite.xlsx file first.")
            return

        # Disable buttons during execution to prevent re-triggering
        self.btn_upload.configure(state=tk.DISABLED)
        self.btn_execute.configure(state=tk.DISABLED)

        # Clear existing logs
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state=tk.DISABLED)

        # Execute tests on a background thread to prevent Tkinter UI freezing
        execution_thread = threading.Thread(target=self._run_tests_thread, daemon=True)
        execution_thread.start()

    def _run_tests_thread(self):
        runner = TestRunner(test_suite_excel=self.file_path, log_widget=self.log_text)
        success = runner.start_execution()

        # Safely update GUI controls from background thread
        self.root.after(0, self._execution_complete, success)

    def _execution_complete(self, success):
        self.btn_upload.configure(state=tk.NORMAL)
        self.btn_execute.configure(state=tk.NORMAL)

        if success:
            messagebox.showinfo("Execution Done", "All test cases have finished executing.\nHTML Report has been generated successfully.")
        else:
            messagebox.showerror("Execution Failed", "An error occurred during test execution.\nPlease check the console logs for detailed error reports.")


if __name__ == "__main__":
    root = tk.Tk()
    app = AutomatedTestRunnerGUI(root)
    root.mainloop()
####################################################################################################################################################

# pip install customtkinter pandas openpyxl uiautomator pillow

import os
import sys
import time
import threading
from datetime import datetime
import tkinter as tk
from tkinter import messagebox, filedialog
import customtkinter as ctk
from PIL import Image
import pandas as pd
from uiautomator import device

# ----------------------------------------------------------------------
# TRY IMPORTING TARGET TEST MODULES (Fallback handled safely if missing)
# ----------------------------------------------------------------------
try:
    from AutomatedTestCases import testcase
    from DMAutomatedTest.DMTestCases import *
    from DMAutomatedTest.DMHelper import DMConstants
except ImportError:
    # Safe fallback so GUI can still launch and be tested visually
    class DMConstants:
        EXECUTION_LOGS = "./logs"

# ----------------------------------------------------------------------
# CUSTOM LOGGER
# ----------------------------------------------------------------------
class Logger(object):
    def __init__(self, file_path, filename):
        self.terminal = sys.stdout
        if not os.path.isdir(file_path):
            os.makedirs(file_path, exist_ok=True)
        file_path = os.path.abspath(os.path.join(file_path, filename))
        self.log = open(file_path, "a", encoding='utf8')

    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)
        self.log.flush()

    def flush(self):
        self.log.flush()
        self.terminal.flush()

# ----------------------------------------------------------------------
# CORE AUTOMATION TEST RUNNER
# ----------------------------------------------------------------------
class TestRunner:
    script_mapping = {
        'SANITY': 'TestCases_DMSANITY',
        'CTR': 'TestCases_DMCTR',
        'FRM': 'TestCases_DMFRM',
        'GGP_S': 'TestCases_DMGGP_S',
        'GGP_F': 'TestCases_DMGGP_F',
        'GPN': 'TestCases_DMGPN',
        'PDT': 'TestCases_DMPDT',
        'PFD': 'TestCases_DMPFD',
        'TSK': 'TestCases_DMTSK',
        'SHP': 'TestCases_DMSHP',
        'PRODUCT': 'TestCases_DMPRODUCT',
        'APD': 'TestCases_DMTSK',
        'OPT': 'TestCases_DMOPT',
        'AIR_CART_AFTER_SANITY': 'TestCases_DMAIRCART_AFTER_SANITY',
        'SST': 'TestCases_DMSystem_SANITY',
        'DFT': 'TestCases_DMDEFECTS',
        'STRESS': 'TestCases_DMApplication_STRESS',
        'AGDNA': 'TestCases_DMAGDNA'
    }

    def __init__(self, test_suite_excel: str):
        self.test_suite_excel = os.path.abspath(test_suite_excel)
        self.build_details_columns = ['Build Key', 'Value']
        self.module_details_columns = ['Script Name', 'Execute']
        self.script_path = os.path.abspath(os.path.dirname(__file__))
        self.passed = 0
        self.failed = 0
        self.total = 0
        self.not_found = 0

    def get_build_number(self):
        try:
            os.system('adb shell input tap 990 45')
            device(resourceId='com.cnh.android.cardmanager:id/tab_menu_1').click()
            system_build = device(resourceId='com.cnh.android.cardmanager:id/card_description')
            if system_build.exists:
                return system_build.info['text']
        except Exception as e:
            print(f"[TestRunner] > Warning fetching ADB build: {e}")
            return None

    def extract_data_excel(self) -> tuple:
        print("[TestRunner] > Reading Excel file")
        excel_raw_data = pd.read_excel(self.test_suite_excel, sheet_name='Modules', engine='openpyxl').fillna('NA')
        separate_config_table_index = list(excel_raw_data['Details']).index('Script Name')

        build_details = excel_raw_data.iloc[0:separate_config_table_index - 1, :2]
        module_details = excel_raw_data.iloc[(separate_config_table_index - 1) + 2:, :2]

        build_details.columns = self.build_details_columns
        module_details.columns = self.module_details_columns

        build_details = build_details.to_dict(orient='records')
        module_details = module_details.to_dict(orient='records')
        print("[TestRunner] > Fetch Details from Excel file")
        return build_details, module_details

    def get_test_cases(self, test_module: str, is_selected: bool = True) -> list:
        print(f"[TestRunner] > Reading Test Cases for Module : {test_module}")
        selected_test_cases_data = pd.read_excel(self.test_suite_excel, sheet_name=test_module)
        if is_selected:
            script_filter = selected_test_cases_data.loc[selected_test_cases_data['Execute'] == "YES"]
        else:
            script_filter = selected_test_cases_data
        
        return script_filter['Test Case Name'].tolist()

    def start_execution(self) -> bool:
        start_time = time.time()
        try:
            build_details, module_details = self.extract_data_excel()
            build_number = self.get_build_number()
            if build_number is None:
                build_number = build_details[0]['Value']
            print(f'[TestRunner] > Software Build [{build_number}]')
            tester_name = build_details[1]['Value']
            execution_log_time = datetime.now().strftime('%y-%m-%d-%H-%M')
            
            sys.stdout = Logger(
                file_path=DMConstants.EXECUTION_LOGS, 
                filename=f'{execution_log_time}_stdout_logs.txt'
            )

            for item in module_details:
                script_name = item['Script Name']
                execution_type = item['Execute']
                if str(execution_type).lower() == 'none':
                    continue
                test_module = self.script_mapping.get(script_name, None)
                if test_module is not None:
                    test_list = []
                    if str(execution_type).lower() == 'selective':
                        test_list = self.get_test_cases(script_name)
                    elif str(execution_type).lower() == 'all':
                        test_list = self.get_test_cases(script_name, is_selected=False)
                    
                    print(f'[TestRunner] > Test Cases Found {test_module} : {len(test_list)}')
                    logger = testcase.logger(tester_name, build_number, test_module)
                    module_start = time.time()
                    
                    for test_id in test_list:
                        print(f' {test_id} '.center(100, '#'))
                        try:
                            self.total += 1
                            testcase_selected = eval(f'{test_module}.{test_id}()')
                            print(f'[TestRunner] > Test case Running {test_module}::{test_id}')
                            logger.start_logging_new_run(start_time=module_start, run_number=0, test_case_name=test_id)
                            status = testcase.testcase_runner(testcase_selected, run_num=0, given_logger=logger)
                            
                            if status:
                                self.passed += 1
                                capture_logs = False
                            else:
                                self.failed += 1
                                capture_logs = True
                            
                            logger.end_current_run_logging(run_number=0, test_case_name=test_id, capture_logs=capture_logs)
                        except (NameError, AttributeError) as not_found:
                            print(f'[TestRunner] > Test Case not found : {str(not_found)}')
                            self.not_found += 1
                        except Exception as E:
                            self.failed += 1
                            print(f'[TestRunner] > Test case Failed : {str(E)}')
                            logger.end_current_run_logging(run_number=0, test_case_name=test_id, capture_logs=True)
                else:
                    print(f'[TestRunner] > Module Not Found : {test_module}')
            
            os.system('adb kill-server')
            print('[TestRunner] > Creating HTML Report...')
            logger.fs_fancy_report("DM")
            print('[TestRunner] > Successfully created HTML Report')
            print(' Execution Status '.center(100, '='))
            print(f' Total: {self.total} | Passed: {self.passed} | Failed: {self.failed} | Skipped: {self.not_found} '.center(100, '='))
            end_time = time.strftime('%H Hours, %M Min, %S Sec', time.gmtime(time.time() - start_time))
            print(f' Total Execution Time : {end_time} '.center(100, '='))
            return True
        except Exception as e:
            print(f"[TestRunner] > Fatal execution error: {e}")
            return False


# ----------------------------------------------------------------------
# CUSTOMTKINTER PROFESSIONAL GUI
# ----------------------------------------------------------------------
COMPANY_NAME = "CNH INDUSTRIAL"
TOOL_NAME = "DM Test Automation Suite"
COPYRIGHT = "© 2026 CNH Industrial | All rights reserved."

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(f"{TOOL_NAME} - GUI")
        self.geometry("350x420")
        self.resizable(False, False)

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.excel_path = None

        # --- 1. HEADER ---
        self.header = ctk.CTkFrame(self, fg_color="#90EE90", corner_radius=0)
        self.header.grid(row=0, column=0, sticky="ew")

        try:
            logo_image = ctk.CTkImage(
                light_image=Image.open("JCI.png"),
                dark_image=Image.open("JCI.png"),
                size=(40, 40)
            )
            self.logo_label = ctk.CTkLabel(self.header, image=logo_image, text="")
        except Exception:
            self.logo_label = ctk.CTkLabel(self.header, text="[LOGO]", font=("Arial", 14, "bold"), text_color="black")
        self.logo_label.pack(side="left", padx=20, pady=15)

        self.company_label = ctk.CTkLabel(
            self.header, 
            text=f"{COMPANY_NAME}\n{TOOL_NAME}",
            font=("Arial", 12, "bold"), 
            text_color="black"
        )
        self.company_label.pack(side="right", padx=20, pady=10)

        # --- 2. MAIN CONTENT ---
        self.main_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.main_frame.grid(row=1, column=0, pady=10, sticky="n")

        # Display Selected File Name
        self.file_label = ctk.CTkLabel(
            self.main_frame, 
            text="No Excel File Selected", 
            text_color="gray", 
            font=("Arial", 11)
        )
        self.file_label.grid(row=0, column=0, pady=(10, 5), padx=20)

        # Upload Excel Button
        self.btn_upload = ctk.CTkButton(
            self.main_frame, 
            text="📁 Upload TestSuite (.xlsx)", 
            command=self.upload_excel
        )
        self.btn_upload.grid(row=1, column=0, pady=8, padx=20)

        # Execute Button (Disabled by default)
        self.btn_execute = ctk.CTkButton(
            self.main_frame, 
            text="▶ Execute Tests", 
            state="disabled",
            fg_color="#38a169", 
            hover_color="#2f855a",
            command=self.run_async_execute
        )
        self.btn_execute.grid(row=2, column=0, pady=8, padx=20)

        # Close Application Button
        self.btn_close = ctk.CTkButton(
            self.main_frame, 
            text="✖ Close App", 
            fg_color="transparent", 
            border_width=1, 
            text_color=("gray10", "#DCE4EE"),
            command=self.destroy
        )
        self.btn_close.grid(row=3, column=0, pady=8, padx=20)

        # --- 3. BOTTOM SECTION ---
        # Status Label
        self.status_label = ctk.CTkLabel(self, text="Ready", text_color="gray", font=("Arial", 11))
        self.status_label.grid(row=2, column=0, pady=(5, 0))

        # Footer
        self.footer = ctk.CTkLabel(self, text=COPYRIGHT, font=("Arial", 10), text_color="gray")
        self.footer.grid(row=3, column=0, pady=(0, 5))

        # Progress Bar (At the bottom)
        self.progress_bar = ctk.CTkProgressBar(self, width=280)
        self.progress_bar.grid(row=4, column=0, pady=(0, 15))
        self.progress_bar.set(0)

    # --- TASKS & HANDLERS ---
    def upload_excel(self):
        file_selected = filedialog.askopenfilename(
            title="Select Test Suite Excel Configuration",
            filetypes=[("Excel Files", "*.xlsx"), ("All Files", "*.*")]
        )
        if file_selected:
            self.excel_path = file_selected
            filename_only = os.path.basename(self.excel_path)
            
            # Truncate visually if file name is too long
            display_name = (filename_only[:24] + '..') if len(filename_only) > 26 else filename_only
            self.file_label.configure(text=f"Selected: {display_name}", text_color=("#1a365d", "#90EE90"))
            
            # Enable execute button
            self.btn_execute.configure(state="normal")
            
            # Upload Success Popup
            messagebox.showinfo("Upload Successful", f"Excel file uploaded successfully:\n{filename_only}")

    def run_async_execute(self):
        if not self.excel_path:
            messagebox.showwarning("Warning", "Please upload a valid TestSuite.xlsx file first.")
            return

        # Disable buttons to prevent duplicate triggers
        self.btn_upload.configure(state="disabled")
        self.btn_execute.configure(state="disabled")
        
        threading.Thread(target=self.execute_task, daemon=True).start()

    def execute_task(self):
        self.status_label.configure(text="Executing Automated Tests...", text_color="orange")
        self.progress_bar.set(0.3)  # Indicate execution has kicked off

        # Run Core Test Runner
        runner = TestRunner(test_suite_excel=self.excel_path)
        success = runner.start_execution()

        # Update Progress Bar to Complete
        self.progress_bar.set(1.0)

        # Re-enable interactive buttons
        self.btn_upload.configure(state="normal")
        self.btn_execute.configure(state="normal")

        if success:
            self.status_label.configure(text="Execution Done!", text_color="green")
            messagebox.showinfo("Execution Done", "All automated test cases finished running successfully!\nHTML Report generated.")
        else:
            self.status_label.configure(text="Execution Failed", text_color="red")
            messagebox.showerror("Execution Failed", "The automated test execution failed or encountered an error.\nPlease review your terminal/file logs.")

if __name__ == "__main__":
    app = App()
    app.mainloop()
