import datetime
import os


def get_latest_files_today(folder_path):
  # Get today's date
  today = datetime.date.today()

  # Ensure directory exists
  if not os.path.exists(folder_path):
    print(f"Error: Directory '{folder_path}' does not exist.")
    return []

  files_today = []

  # Iterate through files in the directory
  for entry in os.scandir(folder_path):
    if entry.is_file():
      # Get the last modification time of the file
      mod_timestamp = entry.stat().st_mtime
      mod_datetime = datetime.datetime.fromtimestamp(mod_timestamp)

      # Check if file was modified today
      if mod_datetime.date() == today:
        files_today.append({
            "name": entry.name,
            "path": entry.path,
            "mod_time": mod_datetime,
        })

  # Sort files by last modification time (newest first)
  files_today.sort(key=lambda x: x["mod_time"], reverse=True)

  return files_today


# --- Usage Example ---
if __name__ == "__main__":
  # Change 'reports' to any directory path you want to scan
  target_folder = "./reports"

  latest_files = get_latest_files_today(target_folder)

  if latest_files:
    print(
        f"Found {len(latest_files)} file(s) modified today ({datetime.date.today()}):\n"
    )
    for file_info in latest_files:
      formatted_time = file_info["mod_time"].strftime("%Y-%m-%d %H:%M:%S")
      print(f"📄 {file_info['name']} (Last Modified: {formatted_time})")
  else:
    print(f"No files modified today ({datetime.date.today()}) were found.")
