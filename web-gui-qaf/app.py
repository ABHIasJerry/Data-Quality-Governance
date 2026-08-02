import os
import io
import glob
import zipfile
import subprocess
from flask import Flask, Response, render_template, request, send_file, send_from_directory

app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
REPORTS_FOLDER = "reports"
TEMPLATE_FOLDER = "templates_folder"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(REPORTS_FOLDER, exist_ok=True)
os.makedirs(TEMPLATE_FOLDER, exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["REPORTS_FOLDER"] = REPORTS_FOLDER
app.config["TEMPLATE_FOLDER"] = TEMPLATE_FOLDER


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/run-command", methods=["POST"])
def run_command():
    """Executes CLI commands streaming output live. Generates sample QAF files for testing."""
    command_type = request.form.get("command", "default")

    commands = {
        "process_data": [
            "python3",
            "-c",
            (
                "import time, os; "
                "prefix = 'Execution_Report_2026'; "
                "print('Starting processing...'); time.sleep(1); "
                "open(f'reports/{prefix}_QAF.html', 'w').write('<html><body><h1>QAF HTML Report</h1></body></html>'); "
                "open(f'reports/{prefix}_QAF.csv', 'w').write('Metric,Status\\nTest1,Pass\\nTest2,Pass'); "
                "print(f'Generated: {prefix}_QAF.html and {prefix}_QAF.csv in reports folder'); "
                "print('Done!')"
            ),
        ],
        "system_info": ["python3", "--version"],
        "custom_script": ["python3", "-c", "print('Running custom python command...')"],
    }

    cmd = commands.get(command_type, ["python3", "-c", "print('Unknown Command')"])

    def generate():
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        for line in iter(process.stdout.readline, ""):
            yield f"data: {line.strip()}\n\n"
        process.stdout.close()
        process.wait()
        yield "data: [PROCESS FINISHED]\n\n"

    return Response(generate(), mimetype="text/event-stream")


@app.route("/upload", methods=["POST"])
def upload_file():
    if "file" not in request.files:
        return "No file part", 400
    file = request.files["file"]
    if file.filename == "":
        return "No selected file", 400
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
    file.save(filepath)
    return f"File '{file.filename}' uploaded successfully to uploads/!"


@app.route("/download-qaf", methods=["GET"])
def download_qaf_reports():
    """Finds dynamic *_QAF.html and *_QAF.csv files in reports/ and bundles them into a ZIP download."""
    reports_dir = app.config["REPORTS_FOLDER"]
    
    html_files = glob.glob(os.path.join(reports_dir, "*_QAF.html"))
    csv_files = glob.glob(os.path.join(reports_dir, "*_QAF.csv"))
    
    all_qaf_files = html_files + csv_files

    if not all_qaf_files:
        return "Error: No *_QAF.html or *_QAF.csv files found in reports/ folder.", 404

    memory_file = io.BytesIO()
    with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
        for file_path in all_qaf_files:
            filename = os.path.basename(file_path)
            zf.write(file_path, arcname=filename)
            
    memory_file.seek(0)
    
    return send_file(
        memory_file,
        mimetype="application/zip",
        as_attachment=True,
        download_name="QAF_Reports.zip"
    )


@app.route("/download-template", methods=["GET"])
def download_template():
    """Downloads the .xlsx template file located in the template/ folder."""
    template_dir = app.config["TEMPLATE_FOLDER"]
    
    # Locate any .xlsx file in the template directory
    xlsx_files = glob.glob(os.path.join(template_dir, "*.xlsx"))
    
    if not xlsx_files:
        return "Error: No .xlsx template file found in template/ folder.", 404

    # Download the first matching xlsx template
    template_path = xlsx_files[0]
    filename = os.path.basename(template_path)
    
    return send_from_directory(
        template_dir,
        filename,
        as_attachment=True
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
