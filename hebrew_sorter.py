import shutil
import exifread
from datetime import datetime
from convertdate import hebrew
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import threading

# --- בדיקת ספריית וידאו ---
try:
    from hachoir.parser import createParser
    from hachoir.metadata import extractMetadata

    HAS_HACHOIR = True
except ImportError:
    HAS_HACHOIR = False


# --- פונקציות הלוגיקה המקוריות שלך (עם התאמות קלות למניעת קריסות) ---

def conversion_to_number_hebrew_date(year, month, day):
    h_year, h_month, h_day = hebrew.from_gregorian(year, month, day)
    return h_year, h_month, h_day


def convert_year_to_letters(year_number):
    heb_letters_dict = {1: "א", 2: "ב", 3: "ג", 4: "ד", 5: "ה", 6: "ו", 7: "ז", 8: "ח", 9: "ט", 10: "י", 20: "כ",
                        30: "ל", 40: "מ", 50: "נ", 60: "ס", 70: "ע", 80: "פ", 90: "צ", 100: "ק", 200: "ר", 300: "ש",
                        400: "ת"}
    year_number %= 1000
    list_for_string_years = []
    hundreds = (year_number // 100) * 100
    if hundreds > 400:
        list_for_string_years.append(heb_letters_dict[400])
        hundreds -= 400
    if hundreds > 0:
        list_for_string_years.append(heb_letters_dict.get(hundreds, ""))
    decades = ((year_number % 100) // 10) * 10
    units = (year_number % 10)
    if decades > 0:
        list_for_string_years.append(heb_letters_dict.get(decades, ""))
    if units > 0:
        list_for_string_years.append(heb_letters_dict.get(units, ""))
    new_str = "".join(list_for_string_years)

    # תיקון קטן למקרה שהמחרוזת קצרה מדי
    if len(new_str) > 1:
        return new_str[:-1] + "'" + new_str[-1]
    return new_str + "'"


def conversion_hebrew_month_to_names_month_2(month_number, year_number):
    month_name_dict = {1: "ניסן", 2: "אייר", 3: "סיון", 4: "תמוז", 5: "אב", 6: "אלול", 7: "תשרי", 8: "חשון", 9: "כסליו",
                       10: "טבת", 11: "שבט", 12: "אדר א", 13: "אדר ב"}
    if month_number == 12:
        if hebrew.leap(year_number):
            return "אדר א"
        else:
            return "אדר"
    return month_name_dict.get(month_number, "לא ידוע")


def retrieving_the_shooting_date_on_video(path):
    if not HAS_HACHOIR:
        return False
    try:
        parser = createParser(str(path))
        if not parser:
            return False
        with parser:
            metadata = extractMetadata(parser)
            if metadata and metadata.has("creation_date"):
                dateObject = metadata.get("creation_date")
                # החזרת טאפל של (שנה, חודש, יום)
                return dateObject.year, dateObject.month, dateObject.day
    except Exception:
        pass
    return False


def retrieving_the_shooting_date(path):
    # הסרת מרכאות אם ישנן (מהקוד המקורי)
    path = str(path)
    if path.startswith('"') and path.endswith('"'):
        path = path[1:-1]

    try:
        with open(path, 'rb') as f:
            # הורדתי את details=False כדי שיעבוד בדיוק כמו במקור
            tags = exifread.process_file(f)
            if 'EXIF DateTimeOriginal' in tags:
                date_tags = tags['EXIF DateTimeOriginal']
                raw_date_string = str(date_tags)

                # המרה לאובייקט תאריך כפי שעשית במקור
                date_object = datetime.strptime(raw_date_string, "%Y:%m:%d %H:%M:%S")
                return date_object.year, date_object.month, date_object.day
    except Exception as e:
        # print(f"Error reading file {path}: {e}") # לדיבאג
        pass
    return False


def get_files_recursively(current_path, extensions, file_list):
    # פונקציית הרקורסיה המקורית שלך
    try:
        for item in current_path.iterdir():
            if item.is_file() and item.suffix.casefold() in extensions:
                file_list.append(item)
            elif item.is_dir():
                get_files_recursively(item, extensions, file_list)
    except Exception:
        pass
    return file_list


# --- ממשק גרפי (GUI) ---

class SorterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("מיון לפי תאריך עברי (גרסה מתוקנת)")
        self.root.geometry("600x400")

        # מסגרת ראשית
        self.main_frame = tk.Frame(root, padx=20, pady=20)
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # כותרת והוראות
        tk.Label(self.main_frame, text="בחר תיקייה למיון:", font=("Arial", 12, "bold")).pack(pady=5)

        self.lbl_path = tk.Label(self.main_frame, text="טרם נבחרה תיקייה", fg="gray", bg="#f0f0f0", relief="sunken",
                                 width=60)
        self.lbl_path.pack(pady=5)

        self.btn_browse = tk.Button(self.main_frame, text="עיון...", command=self.browse_folder, bg="#DDDDDD",
                                    font=("Arial", 10))
        self.btn_browse.pack(pady=5)

        # מד התקדמות
        tk.Label(self.main_frame, text="התקדמות:", font=("Arial", 10)).pack(pady=(20, 5))
        self.progress = ttk.Progressbar(self.main_frame, orient=tk.HORIZONTAL, length=500, mode='determinate')
        self.progress.pack(pady=5)

        self.status_label = tk.Label(self.main_frame, text="מוכן לפעולה", font=("Arial", 10), fg="blue")
        self.status_label.pack(pady=5)

        # כפתור התחלה
        self.btn_start = tk.Button(self.main_frame, text="התחל מיון", command=self.start_sorting_thread,
                                   state=tk.DISABLED, bg="#4CAF50", fg="white", font=("Arial", 12, "bold"), padx=20,
                                   pady=5)
        self.btn_start.pack(pady=20)

        self.selected_path = None

    def browse_folder(self):
        folder_selected = filedialog.askdirectory()
        if folder_selected:
            self.selected_path = Path(folder_selected)
            self.lbl_path.config(text=str(self.selected_path), fg="black")
            self.btn_start.config(state=tk.NORMAL)

    def start_sorting_thread(self):
        self.btn_start.config(state=tk.DISABLED)
        self.btn_browse.config(state=tk.DISABLED)
        threading.Thread(target=self.run_sorting, daemon=True).start()

    def run_sorting(self):
        try:
            self.status_label.config(text="סורק קבצים...")

            IMAGE_EXTENSIONS = [".jpg", ".png", ".jpeg"]
            VIDEO_EXTENSIONS = [".mp4", ".mov", ".avi", ".mkv", ".webm"]
            # המרה לסטים לחיפוש מהיר יותר, אך שימוש בפונקציה הרקורסיבית שלך
            ALL_EXTENSIONS_SET = set(IMAGE_EXTENSIONS + VIDEO_EXTENSIONS)

            files_to_process = []
            if self.selected_path.is_file():
                files_to_process.append(self.selected_path)
            else:
                # שימוש בפונקציה המקורית שלך לסריקה
                get_files_recursively(self.selected_path, ALL_EXTENSIONS_SET, files_to_process)

            total_files = len(files_to_process)
            if total_files == 0:
                messagebox.showinfo("מידע", "לא נמצאו קבצים מתאימים בתיקייה שנבחרה.")
                self.reset_ui()
                return

            # הגדרת תיקיית יעד
            BASE_FOLDER_NAME = "תמונות והסרטות ממויינות לפי תאריכים"
            BASE_PATH = Path.home().joinpath(BASE_FOLDER_NAME)
            BASE_PATH.mkdir(parents=True, exist_ok=True)

            success = 0
            skipped = 0
            errors = 0

            for i, full_path_object in enumerate(files_to_process):
                # עדכון GUI
                self.update_progress(i, total_files, full_path_object.name)

                name_of_dir = ""
                gregorian_date = False

                # זיהוי סוג קובץ וחילוץ תאריך
                suffix = full_path_object.suffix.lower()
                if suffix in IMAGE_EXTENSIONS:
                    gregorian_date = retrieving_the_shooting_date(str(full_path_object))
                    name_of_dir = "תמונות"
                elif suffix in VIDEO_EXTENSIONS:
                    gregorian_date = retrieving_the_shooting_date_on_video(str(full_path_object))
                    name_of_dir = "הסרטות"

                if gregorian_date:
                    try:
                        # המרה לעברי
                        h_year, h_month, h_day = conversion_to_number_hebrew_date(*gregorian_date)
                        year_str = convert_year_to_letters(h_year)
                        month_str = conversion_hebrew_month_to_names_month_2(h_month, h_year)

                        # יצירת נתיב יעד
                        target_dir = BASE_PATH.joinpath(name_of_dir, year_str, month_str)
                        target_dir.mkdir(parents=True, exist_ok=True)

                        # טיפול בכפילויות
                        target_name = full_path_object.name
                        counter = 1
                        while target_dir.joinpath(target_name).exists():
                            stem = full_path_object.stem
                            target_name = f"{stem} ({counter}){full_path_object.suffix}"
                            counter += 1

                        target_path = target_dir.joinpath(target_name)

                        # העברה
                        shutil.move(str(full_path_object), str(target_path))
                        success += 1

                    except Exception as e:
                        print(f"Failed to move {full_path_object.name}: {e}")
                        errors += 1
                else:
                    # לא נמצא תאריך
                    skipped += 1

            messagebox.showinfo("סיום",
                                f"התהליך הסתיים!\n\nהועברו בהצלחה: {success}\nללא תאריך (לא הועברו): {skipped}\nשגיאות: {errors}\n\nהקבצים נמצאים ב:\n{BASE_PATH}")

        except Exception as e:
            messagebox.showerror("שגיאה", f"התרחשה שגיאה כללית:\n{e}")
        finally:
            self.reset_ui()

    def update_progress(self, index, total, filename):
        percentage = ((index + 1) / total) * 100
        self.root.after(0, lambda: self.progress.config(value=percentage))
        self.root.after(0, lambda: self.status_label.config(text=f"מעבד: {filename}"))

    def reset_ui(self):
        self.root.after(0, lambda: self.btn_start.config(state=tk.NORMAL))
        self.root.after(0, lambda: self.btn_browse.config(state=tk.NORMAL))
        self.root.after(0, lambda: self.status_label.config(text="מוכן"))
        self.root.after(0, lambda: self.progress.config(value=0))


if __name__ == "__main__":
    root = tk.Tk()
    app = SorterApp(root)
    root.mainloop()