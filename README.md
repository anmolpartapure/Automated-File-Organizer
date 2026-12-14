# Automated File Organizer

A local Windows desktop app built with Python and Tkinter. It sorts the files in one folder by extension. The app uses the Python standard library and works offline.

## Start here

1. Double-click **Start Organizer.bat**. A console may briefly appear.
2. Click **Choose folder** and select a folder you want to tidy. Try a folder containing a few sample files first.
3. Check the preview. Double-click a row to see both paths or the reason a file was skipped.
4. Click **Organize files** to move the ready files into subfolders. The button shows how many files will move.
5. Select **Open reports** for a record of the run. Use **Refresh preview** to scan again.

The app moves files in place. There is no automatic undo. To reverse a move, use the source and destination in the report and move the file back in File Explorer.

## What happens to files

| Example input | Destination |
| --- | --- |
| photo.JPG | Images/photo.JPG |
| notes.pdf | Documents/notes.pdf |
| sales.xlsx | Spreadsheets/sales.xlsx |
| talk.pptx | Presentations/talk.pptx |
| clip.mp4 | Videos/clip.mp4 |
| recording.wav | Audio/recording.wav |
| backup.tar.gz | Archives/backup.tar.gz |
| setup.msi | Installers/setup.msi |
| app.js | Code/app.js |
| draft.psd | Design/draft.psd |
| heading.ttf | Fonts/heading.ttf |
| unknown.xyz or README | Others/ |

Category folders are created as needed. Existing subfolders are never scanned recursively. Files already in category folders are left in place. If Documents/notes.pdf already exists, the incoming copy becomes notes (1).pdf, then notes (2).pdf and so on. Both copies are kept even when their contents are identical. The app checks again at move time, so the number can change after the preview.

The organizer skips links, Windows reparse points (including some cloud files), hidden and system files, common temporary downloads and shortcuts. Files starting with a dot, tilde or dollar sign are also skipped. Choose a personal data folder. Avoid application folders and active code projects because moving their files may break them.

## Automatic sorting

Turn on **Auto-organize** and confirm. This includes existing files and new arrivals. The app checks the folder every 30 seconds while open, even when minimized. A file must have matching identity, size and modification time across two consecutive checks. Long pauses in a download can look like a completed file, so use a finished-download folder where possible.

Turn off the checkbox or close the app to stop. Automatic sorting starts off each time you open the app. A processing error pauses automatic sorting so you can review the results and fix the issue. Close any program using a locked file, refresh the preview and try again.

## Reports

Each run writes a timestamped UTF-8 text file inside the project's reports folder. A report includes the folder, per-file paths, outcomes, numbering, errors and totals. A START line without a matching outcome can indicate an interrupted move. Check both paths before retrying. If a report cannot be opened, the run stops before moving files. GUI previews and idle checks do not create routine reports.

Reports contain local file paths. Keep them private when sharing the project.

## Run from a terminal

Requires Python 3.10 or later with Tkinter and Python on PATH. No pip installs are needed. From PowerShell in the project folder, use any of the following commands. Replace the sample folder with your own.

    python -B app.py
    python -B organizer.py "C:\Example\Inbox"
    python -B organizer.py "C:\Example\Inbox" --apply
    python -B -m unittest -v

The second command previews the folder and writes a report. The third performs one unattended run, suitable for Windows Task Scheduler. It exits with code 1 for a run or file error and 0 on success. The last command runs the tests using temporary files.

## Project files

- **app.py** contains the Tkinter interface, worker thread, progress queue and automatic checks.
- **organizer.py** contains classification, duplicate handling, moves, reports and command-line options. Edit CATEGORIES near the top to add file extensions, then restart the app.
- **test_organizer.py** covers file handling, reporting and automatic sorting.
- **Start Organizer.bat** starts the Windows interface.

Use **Ctrl+O** to choose a folder and **F5** to refresh in manual mode. If the launcher does not open, run the first terminal command above to see any Python startup error.
