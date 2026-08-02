# Dynamic QAF Report & Excel Template Web CLI Controller

This project provides a web-based UI that executes command-line tasks, streams terminal output live, allows downloading input `.xlsx` templates from `template/` folder, and packages dynamic reports into a downloadable ZIP archive.

## Key Features
- **Download Excel Template**: Dedicated button to download `.xlsx` input template files located in `template/`.
- **Dynamic File Name Search**: Automatically checks `reports/` folder for any generated files matching `*_QAF.html` and `*_QAF.csv`.
- **Zip Compression**: Bundles all matching QAF report files into a single `QAF_Reports.zip` for download.
- **Live Terminal Execution**: Real-time console log streaming.

## Project Layout
```text
cli-gui-app/
├── app.py
├── template/          <-- Place your input_template.xlsx file here
│   └── input_template.xlsx
├── templates/         <-- HTML layout templates for Flask
│   └── index.html
├── reports/           <-- Stores generated QAF reports
└── uploads/           <-- Stores user-uploaded files
```

## How to Run
1. Install requirements:
   ```bash
   pip install flask openpyxl
   ```
2. Start application:
   ```bash
   python app.py
   ```
3. Open `http://localhost:5000` in your web browser.
