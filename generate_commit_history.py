import subprocess
from pathlib import Path

REPO_URL = "https://github.com/2025aa05512/ServiceMate_Group108"
OUTPUT_FILE = "commit_history.txt"

# Get Git commit history
command = [
    "git", "log",
    "--date=format:%Y-%m-%d %H:%M:%S",
    "--pretty=format:"
    "------------------------------------------------------------%n"
    "Commit ID : %H%n"
    "Author    : %an%n"
    "Date      : %ad%n"
    "Message   : %s%n"
    f"Link      : {REPO_URL}/commit/%H%n"
    "Files Modified:",
    "--name-status"
]

history = subprocess.check_output(
    command, encoding="utf-8"
)

# Get contributor summary
contributors = subprocess.check_output(
    ["git", "shortlog", "-sn", "HEAD"],
    encoding="utf-8"
)

# Write output file
with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
    file.write("SERVICEMATE - GROUP 108\n")
    file.write("MINI PROJECT 1 - GIT COMMIT HISTORY\n")
    file.write(f"Repository: {REPO_URL}\n\n")

    file.write("CONTRIBUTION SUMMARY\n")
    file.write("====================\n")
    file.write(contributors)

    file.write("\nDETAILED COMMIT HISTORY\n")
    file.write("=======================\n")
    file.write(history)

print("Commit history generated successfully!")
print(f"File location: {Path(OUTPUT_FILE).resolve()}")