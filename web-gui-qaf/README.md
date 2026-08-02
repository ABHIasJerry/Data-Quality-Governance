# Dynamic QAF Report Generator & Web CLI Controller

This project provides a web-based UI that executes command-line tasks, streams terminal output live, and packages dynamic reports into a downloadable ZIP archive.

## Key Features
- **Dynamic File Name Search**: Automatically checks the `reports/` folder for any generated files matching `*_QAF.html` and `*_QAF.csv`.
- **Zip Compression**: Bundles all matching QAF report files into a single `QAF_Reports.zip` for download.
- **Live Terminal Execution**: Real-time console log streaming.

## How to Run
1. Install Flask:
   ```bash
   pip install flask
   ```
2. Start the app:
   ```bash
   python app.py
   ```
3. Open `http://localhost:5000` in your web browser.
