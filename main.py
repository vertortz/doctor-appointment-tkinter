import csv
import os
import re
import tempfile
import tkinter as tk
import uuid
from datetime import date, datetime
from pathlib import Path
from tkinter import messagebox, ttk


APP_TITLE = "Запись на приём к врачу"
DATE_FORMAT = "%d.%m.%Y"
MAX_COMPLAINTS_LENGTH = 300
STATUSES = ("Запланирован", "Пациент принят", "Отменён", "Пациент не явился")
TIMES = tuple(f"{hour:02d}:00" for hour in range(9, 18))
ALL_FILTER = "Все"
CSV_FIELDS = (
    "id",
    "patient",
    "iin",
    "birth_date",
    "age",
    "phone",
    "email",
    "specialty",
    "doctor",
    "date",
    "time",
    "visit_type",
    "format",
    "complaints",
    "status",
)

DOCTORS = {
    "Терапевт": ("Иванова Анна Сергеевна", "Петров Алексей Викторович"),
    "Кардиолог": ("Сидорова Мария Павловна", "Ким Дмитрий Олегович"),
    "Невролог": ("Кузнецова Елена Андреевна", "Смирнов Илья Романович"),
    "Офтальмолог": ("Ахметова Алия Нурлановна", "Волков Сергей Игоревич"),
    "Педиатр": ("Нуртаева Динара Ерлановна", "Морозова Ольга Викторовна"),
}


def calculate_age(birth_date, today=None):
    """Return a patient's age in years for a parsed date of birth."""
    today = today or date.today()
    return today.year - birth_date.year - (
        (today.month, today.day) < (birth_date.month, birth_date.day)
    )


def validate_form(data, complaints, today=None):
    """Validate form data and return an error message or None."""
    today = today or date.today()

    required = (
        ("Ф. И. О.", data["patient"].strip()),
        ("ИИН", data["iin"].strip()),
        ("Дата рождения", data["birth_date"].strip()),
        ("Телефон", data["phone"].strip()),
        ("Электронная почта", data["email"].strip()),
        ("Специальность", data["specialty"].strip()),
        ("Врач", data["doctor"].strip()),
        ("Дата приёма", data["date"].strip()),
        ("Время", data["time"].strip()),
    )
    for label, value in required:
        if not value:
            return f"Заполните поле «{label}»."

    if not re.fullmatch(r"[0-9]{12}", data["iin"].strip()):
        return "ИИН должен содержать ровно 12 цифр."

    birth_date_text = data["birth_date"].strip()
    if not re.fullmatch(r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}", birth_date_text):
        return "Дата рождения должна быть в формате ДД.ММ.ГГГГ."
    try:
        birth_date = datetime.strptime(birth_date_text, DATE_FORMAT).date()
    except ValueError:
        return "Дата рождения должна быть в формате ДД.ММ.ГГГГ."
    if birth_date > today:
        return "Дата рождения не может быть в будущем."
    age = calculate_age(birth_date, today)
    if age > 120:
        return "Проверьте дату рождения: возраст не может превышать 120 лет."

    phone = data["phone"].strip()
    if not re.fullmatch(r"[0-9+()\-\s]{7,20}", phone) or not any(
        character.isdigit() for character in phone
    ):
        return "Телефон должен содержать цифры и допустимые символы: +, -, пробел, скобки."

    email = data["email"].strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return "Введите корректный адрес электронной почты."

    if data["specialty"] not in DOCTORS:
        return "Выберите специальность из списка."
    if data["doctor"] not in DOCTORS[data["specialty"]]:
        return "Выберите врача из списка для выбранной специальности."

    appointment_date_text = data["date"].strip()
    if not re.fullmatch(r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}", appointment_date_text):
        return "Дата приёма должна быть в формате ДД.ММ.ГГГГ."
    try:
        appointment_date = datetime.strptime(appointment_date_text, DATE_FORMAT).date()
    except ValueError:
        return "Дата приёма должна быть в формате ДД.ММ.ГГГГ."
    if appointment_date < today:
        return "Нельзя записаться на прошедшую дату."
    if data["time"] not in TIMES:
        return "Выберите время приёма из списка."
    if data["visit_type"] not in ("Первичный", "Повторный"):
        return "Выберите тип приёма."
    if data["format"] not in ("Очный", "Онлайн"):
        return "Выберите формат приёма."
    if len(complaints) > MAX_COMPLAINTS_LENGTH:
        return f"Описание жалоб не должно превышать {MAX_COMPLAINTS_LENGTH} символов."

    return None


def load_records(csv_path):
    """Read appointments from CSV, raising errors for malformed files."""
    path = Path(csv_path)
    if not path.exists():
        return []

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None or not set(CSV_FIELDS).issubset(reader.fieldnames):
            raise ValueError("В CSV-файле отсутствуют обязательные столбцы.")

        records = []
        seen_ids = set()
        for line_number, row in enumerate(reader, start=2):
            if not row.get("id") or not row.get("patient"):
                raise ValueError(f"В строке {line_number} не хватает обязательных данных.")
            if row["id"] in seen_ids:
                raise ValueError(f"В строке {line_number} повторяется идентификатор записи.")
            if row.get("status") not in STATUSES:
                raise ValueError(f"В строке {line_number} указан неизвестный статус.")
            seen_ids.add(row["id"])
            records.append({field: row.get(field, "") for field in CSV_FIELDS})
        return records


def save_records(csv_path, records):
    """Atomically save the complete appointment list to CSV."""
    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as file:
            temporary_path = file.name
            writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
            writer.writeheader()
            writer.writerows(records)
        os.replace(temporary_path, path)
    except (OSError, csv.Error):
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)
        raise


class AppointmentApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1180x790")
        self.root.minsize(950, 650)

        self.csv_path = Path(__file__).resolve().with_name("appointments.csv")
        self.records = []
        self.storage_error = False
        self.editing_id = None
        self.patient_vars = {
            "patient": tk.StringVar(),
            "iin": tk.StringVar(),
            "birth_date": tk.StringVar(),
            "phone": tk.StringVar(),
            "email": tk.StringVar(),
        }
        self.specialty_var = tk.StringVar()
        self.doctor_var = tk.StringVar()
        self.appointment_date_var = tk.StringVar()
        self.time_var = tk.StringVar()
        self.visit_type_var = tk.StringVar(value="Первичный")
        self.format_var = tk.StringVar(value="Очный")
        self.age_var = tk.StringVar(value="Возраст: —")
        self.complaints_count_var = tk.StringVar(value=f"0 / {MAX_COMPLAINTS_LENGTH}")
        self.search_var = tk.StringVar()
        self.doctor_filter_var = tk.StringVar(value=ALL_FILTER)
        self.date_filter_var = tk.StringVar()
        self.status_filter_var = tk.StringVar(value=ALL_FILTER)
        self.status_choice_var = tk.StringVar(value=STATUSES[0])

        self._configure_style()
        self._build_ui()
        self._bind_events()
        self._load_startup_data()
        self.refresh_table()

    def _configure_style(self):
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Title.TLabel", font=("Segoe UI", 18, "bold"))
        style.configure("Subtitle.TLabel", foreground="#5c6773")
        style.configure("Treeview", rowheight=27, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"))

    def _build_ui(self):
        shell = ttk.Frame(self.root, padding=14)
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(2, weight=1)

        heading = ttk.Frame(shell)
        heading.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(heading, text=APP_TITLE, style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            heading,
            text="Регистрация пациентов и управление расписанием",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        self._build_form(shell)
        self._build_table(shell)

    def _build_form(self, parent):
        form = ttk.LabelFrame(parent, text="Данные пациента и приём", padding=10)
        form.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        for column in range(4):
            form.columnconfigure(column, weight=1)

        fields = (
            ("Фамилия, имя, отчество *", "patient"),
            ("ИИН (12 цифр) *", "iin"),
            ("Дата рождения (ДД.ММ.ГГГГ) *", "birth_date"),
            ("Телефон *", "phone"),
            ("Электронная почта *", "email"),
        )
        for index, (label, key) in enumerate(fields):
            row, column = divmod(index, 2)
            cell = ttk.Frame(form)
            cell.grid(row=row, column=column, sticky="ew", padx=(0, 12), pady=4)
            ttk.Label(cell, text=label).pack(anchor="w")
            ttk.Entry(cell, textvariable=self.patient_vars[key]).pack(fill="x", pady=(3, 0))

        ttk.Label(form, textvariable=self.age_var, foreground="#52616b").grid(
            row=2, column=0, sticky="w", padx=2, pady=4
        )

        options = (
            ("Специальность *", self.specialty_var, tuple(DOCTORS), "specialty"),
            ("Врач *", self.doctor_var, (), "doctor"),
            ("Дата приёма *", self.appointment_date_var, (), "date"),
            ("Время *", self.time_var, TIMES, "time"),
        )
        for index, (label, variable, values, field_type) in enumerate(options):
            row = index // 2 + 3
            column = index % 2
            cell = ttk.Frame(form)
            cell.grid(row=row, column=column, sticky="ew", padx=(0, 12), pady=4)
            ttk.Label(cell, text=label).pack(anchor="w")
            if field_type == "specialty":
                control = ttk.Combobox(
                    cell, textvariable=variable, values=values, state="readonly"
                )
            elif field_type == "doctor":
                control = ttk.Combobox(cell, textvariable=variable, state="readonly")
                self.doctor_combo = control
            elif field_type == "time":
                control = ttk.Combobox(
                    cell, textvariable=variable, values=values, state="readonly"
                )
            else:
                control = ttk.Entry(cell, textvariable=variable)
            control.pack(fill="x", pady=(3, 0))

        radio_frame = ttk.Frame(form)
        radio_frame.grid(row=5, column=2, columnspan=2, sticky="w", pady=4)
        ttk.Label(radio_frame, text="Тип приёма").grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(
            radio_frame, text="Первичный", value="Первичный", variable=self.visit_type_var
        ).grid(row=1, column=0, sticky="w")
        ttk.Radiobutton(
            radio_frame, text="Повторный", value="Повторный", variable=self.visit_type_var
        ).grid(row=1, column=1, sticky="w", padx=(8, 0))
        ttk.Label(radio_frame, text="Формат").grid(row=2, column=0, sticky="w", pady=(4, 0))
        ttk.Radiobutton(
            radio_frame, text="Очный", value="Очный", variable=self.format_var
        ).grid(row=3, column=0, sticky="w")
        ttk.Radiobutton(
            radio_frame, text="Онлайн", value="Онлайн", variable=self.format_var
        ).grid(row=3, column=1, sticky="w", padx=(8, 0))

        complaints_frame = ttk.Frame(form)
        complaints_frame.grid(row=6, column=0, columnspan=4, sticky="ew", pady=(5, 0))
        complaints_frame.columnconfigure(0, weight=1)
        ttk.Label(complaints_frame, text="Жалобы (до 300 символов)").grid(
            row=0, column=0, sticky="w"
        )
        self.complaints_text = tk.Text(complaints_frame, height=3, wrap="word", undo=True)
        self.complaints_text.grid(row=1, column=0, sticky="ew", pady=(3, 0))
        self.complaints_text.bind("<KeyPress>", self._limit_complaints_key)
        self.complaints_text.bind("<<Paste>>", self._paste_complaints)
        self.complaints_text.bind("<<Modified>>", self._update_complaints_count)
        ttk.Label(complaints_frame, textvariable=self.complaints_count_var).grid(
            row=2, column=0, sticky="e"
        )

        actions = ttk.Frame(form)
        actions.grid(row=7, column=0, columnspan=4, sticky="ew", pady=(7, 0))
        self.submit_button = ttk.Button(
            actions,
            text="Записаться на приём",
            style="Primary.TButton",
            command=self.register_or_update,
        )
        self.submit_button.pack(side="left")
        ttk.Button(actions, text="Очистить форму", command=self.clear_form).pack(
            side="left", padx=(7, 0)
        )
        self.cancel_edit_button = ttk.Button(
            actions, text="Отменить редактирование", command=self.clear_form
        )

    def _build_table(self, parent):
        section = ttk.LabelFrame(parent, text="Записи на приём", padding=8)
        section.grid(row=2, column=0, sticky="nsew")
        section.columnconfigure(0, weight=1)
        section.rowconfigure(1, weight=1)

        filters = ttk.Frame(section)
        filters.grid(row=0, column=0, sticky="ew", pady=(0, 7))
        ttk.Label(filters, text="Поиск (Ф. И. О. / ИИН):").pack(side="left")
        search_entry = ttk.Entry(filters, textvariable=self.search_var, width=25)
        search_entry.pack(side="left", padx=(5, 12))
        ttk.Label(filters, text="Врач:").pack(side="left")
        doctor_values = [ALL_FILTER] + [
            doctor for doctors in DOCTORS.values() for doctor in doctors
        ]
        ttk.Combobox(
            filters,
            textvariable=self.doctor_filter_var,
            values=doctor_values,
            state="readonly",
            width=24,
        ).pack(side="left", padx=(5, 12))
        ttk.Label(filters, text="Дата:").pack(side="left")
        ttk.Entry(filters, textvariable=self.date_filter_var, width=12).pack(
            side="left", padx=(5, 12)
        )
        ttk.Label(filters, text="Статус:").pack(side="left")
        ttk.Combobox(
            filters,
            textvariable=self.status_filter_var,
            values=(ALL_FILTER,) + STATUSES,
            state="readonly",
            width=20,
        ).pack(side="left", padx=(5, 8))
        ttk.Button(filters, text="Показать все", command=self.reset_filters).pack(side="left")

        table_frame = ttk.Frame(section)
        table_frame.grid(row=1, column=0, sticky="nsew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        columns = ("patient", "doctor", "specialty", "date", "time", "format", "status")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="browse")
        headers = {
            "patient": ("Пациент", 170),
            "doctor": ("Врач", 175),
            "specialty": ("Специальность", 115),
            "date": ("Дата", 88),
            "time": ("Время", 65),
            "format": ("Формат", 75),
            "status": ("Статус", 130),
        }
        for column, (heading, width) in headers.items():
            self.tree.heading(column, text=heading)
            self.tree.column(column, width=width, minwidth=60, anchor="w")

        vertical_scrollbar = ttk.Scrollbar(
            table_frame, orient="vertical", command=self.tree.yview
        )
        horizontal_scrollbar = ttk.Scrollbar(
            table_frame, orient="horizontal", command=self.tree.xview
        )
        self.tree.configure(
            yscrollcommand=vertical_scrollbar.set, xscrollcommand=horizontal_scrollbar.set
        )
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        for status, color in (
            ("Запланирован", "#fff4cc"),
            ("Пациент принят", "#d9f2df"),
            ("Отменён", "#f0f0f0"),
            ("Пациент не явился", "#f9dddd"),
        ):
            self.tree.tag_configure(status, background=color)

        controls = ttk.Frame(section)
        controls.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        ttk.Button(controls, text="Подробности", command=self.show_details).pack(side="left")
        ttk.Button(controls, text="Изменить", command=self.start_edit).pack(
            side="left", padx=(6, 0)
        )
        ttk.Button(controls, text="Отменить запись", command=self.cancel_appointment).pack(
            side="left", padx=(6, 0)
        )
        ttk.Button(controls, text="Удалить", command=self.delete_appointment).pack(
            side="left", padx=(6, 12)
        )
        ttk.Label(controls, text="Новый статус:").pack(side="left")
        ttk.Combobox(
            controls,
            textvariable=self.status_choice_var,
            values=STATUSES,
            state="readonly",
            width=19,
        ).pack(side="left", padx=(5, 6))
        ttk.Button(controls, text="Изменить статус", command=self.change_status).pack(side="left")
        self.count_label = ttk.Label(controls, text="")
        self.count_label.pack(side="right")

    def _bind_events(self):
        self.specialty_var.trace_add("write", self._update_doctors)
        self.patient_vars["birth_date"].trace_add("write", self._update_age)
        for variable in (
            self.search_var,
            self.doctor_filter_var,
            self.date_filter_var,
            self.status_filter_var,
        ):
            variable.trace_add("write", lambda *_: self.refresh_table())
        self.tree.bind("<Double-1>", lambda _event: self.show_details())

    def _load_startup_data(self):
        self.storage_error = False
        try:
            self.records = load_records(self.csv_path)
        except (OSError, csv.Error, ValueError) as error:
            messagebox.showerror(
                "Ошибка загрузки",
                f"Не удалось загрузить файл записей:\n{error}",
                parent=self.root,
            )
            self.records = []
            self.storage_error = True

    def _update_doctors(self, *_args):
        doctors = DOCTORS.get(self.specialty_var.get(), ())
        self.doctor_combo.configure(values=doctors)
        if self.doctor_var.get() not in doctors:
            self.doctor_var.set("")

    def _update_age(self, *_args):
        try:
            birth_date = datetime.strptime(
                self.patient_vars["birth_date"].get().strip(), DATE_FORMAT
            ).date()
            if birth_date > date.today():
                self.age_var.set("Возраст: дата в будущем")
            else:
                self.age_var.set(f"Возраст: {calculate_age(birth_date)} лет")
        except ValueError:
            self.age_var.set("Возраст: —")

    def _complaints_value(self):
        return self.complaints_text.get("1.0", "end-1c")

    def _limit_complaints_key(self, event):
        if event.keysym in ("BackSpace", "Delete", "Left", "Right", "Up", "Down", "Home", "End"):
            return None
        if event.state & 0x4 or event.state & 0x8:
            return None
        if not event.char or not event.char.isprintable():
            return None
        try:
            selected = len(self.complaints_text.get("sel.first", "sel.last"))
        except tk.TclError:
            selected = 0
        current = len(self._complaints_value())
        if current - selected + len(event.char) > MAX_COMPLAINTS_LENGTH:
            self.root.bell()
            return "break"
        return None

    def _paste_complaints(self, _event=None):
        try:
            pasted = self.root.clipboard_get()
        except tk.TclError:
            return "break"
        try:
            selected_length = len(self.complaints_text.get("sel.first", "sel.last"))
            start = self.complaints_text.index("sel.first")
            end = self.complaints_text.index("sel.last")
        except tk.TclError:
            selected_length = 0
            start = end = self.complaints_text.index("insert")
        current_length = len(self._complaints_value())
        if current_length - selected_length + len(pasted) > MAX_COMPLAINTS_LENGTH:
            messagebox.showwarning(
                "Ограничение текста",
                f"Можно ввести не более {MAX_COMPLAINTS_LENGTH} символов.",
                parent=self.root,
            )
            return "break"
        self.complaints_text.delete(start, end)
        self.complaints_text.insert(start, pasted)
        return "break"

    def _update_complaints_count(self, _event=None):
        if self.complaints_text.edit_modified():
            self.complaints_count_var.set(
                f"{len(self._complaints_value())} / {MAX_COMPLAINTS_LENGTH}"
            )
            self.complaints_text.edit_modified(False)

    def _form_data(self):
        data = {key: variable.get() for key, variable in self.patient_vars.items()}
        data.update(
            {
                "specialty": self.specialty_var.get(),
                "doctor": self.doctor_var.get(),
                "date": self.appointment_date_var.get(),
                "time": self.time_var.get(),
                "visit_type": self.visit_type_var.get(),
                "format": self.format_var.get(),
            }
        )
        return data

    def register_or_update(self):
        if self.storage_error:
            messagebox.showerror(
                "Хранилище недоступно",
                "Исправьте файл appointments.csv и перезапустите приложение, "
                "чтобы не потерять существующие записи.",
                parent=self.root,
            )
            return
        data = self._form_data()
        complaints = self._complaints_value()
        error = validate_form(data, complaints)
        if error:
            messagebox.showerror("Проверьте данные", error, parent=self.root)
            return

        appointment_date = datetime.strptime(data["date"].strip(), DATE_FORMAT).date()
        if self._has_conflict(
            data["doctor"], appointment_date.strftime(DATE_FORMAT), data["time"], self.editing_id
        ):
            messagebox.showwarning(
                "Время занято",
                "У этого врача уже есть запись на выбранные дату и время. "
                "Выберите другое свободное время.",
                parent=self.root,
            )
            return

        birth_date = datetime.strptime(data["birth_date"].strip(), DATE_FORMAT).date()
        record = {
            "id": self.editing_id or str(uuid.uuid4()),
            "patient": data["patient"].strip(),
            "iin": data["iin"].strip(),
            "birth_date": birth_date.strftime(DATE_FORMAT),
            "age": str(calculate_age(birth_date)),
            "phone": data["phone"].strip(),
            "email": data["email"].strip(),
            "specialty": data["specialty"],
            "doctor": data["doctor"],
            "date": appointment_date.strftime(DATE_FORMAT),
            "time": data["time"],
            "visit_type": data["visit_type"],
            "format": data["format"],
            "complaints": complaints.strip(),
            "status": STATUSES[0],
        }
        if self.editing_id:
            record_index = next(
                index
                for index, item in enumerate(self.records)
                if item["id"] == self.editing_id
            )
            record["status"] = self.records[record_index]["status"]
            self.records[record_index] = record
            success_message = "Данные записи успешно изменены."
        else:
            self.records.append(record)
            success_message = "Запись на приём успешно зарегистрирована."

        try:
            save_records(self.csv_path, self.records)
        except (OSError, csv.Error) as error:
            messagebox.showerror(
                "Ошибка сохранения",
                f"Не удалось сохранить запись:\n{error}",
                parent=self.root,
            )
            self._load_startup_data()
            self.refresh_table()
            return

        self.refresh_table()
        self.clear_form()
        messagebox.showinfo("Готово", success_message, parent=self.root)

    def clear_form(self):
        self.editing_id = None
        for variable in self.patient_vars.values():
            variable.set("")
        self.specialty_var.set("")
        self.doctor_var.set("")
        self.appointment_date_var.set("")
        self.time_var.set("")
        self.visit_type_var.set("Первичный")
        self.format_var.set("Очный")
        self.complaints_text.delete("1.0", "end")
        self.complaints_text.edit_modified(False)
        self.complaints_count_var.set(f"0 / {MAX_COMPLAINTS_LENGTH}")
        self.submit_button.configure(text="Записаться на приём")
        self.cancel_edit_button.pack_forget()

    def _selected_record(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning(
                "Запись не выбрана", "Сначала выберите запись в таблице.", parent=self.root
            )
            return None
        record_id = selection[0]
        return next((record for record in self.records if record["id"] == record_id), None)

    def start_edit(self):
        record = self._selected_record()
        if not record:
            return
        for key in self.patient_vars:
            self.patient_vars[key].set(record[key])
        self.specialty_var.set(record["specialty"])
        self.doctor_var.set(record["doctor"])
        self.appointment_date_var.set(record["date"])
        self.time_var.set(record["time"])
        self.visit_type_var.set(record["visit_type"])
        self.format_var.set(record["format"])
        self.complaints_text.delete("1.0", "end")
        self.complaints_text.insert("1.0", record["complaints"])
        self.complaints_count_var.set(
            f"{len(record['complaints'])} / {MAX_COMPLAINTS_LENGTH}"
        )
        self.editing_id = record["id"]
        self.submit_button.configure(text="Сохранить изменения")
        self.cancel_edit_button.pack(side="left", padx=(7, 0))
        self.root.focus_force()

    def show_details(self):
        record = self._selected_record()
        if not record:
            return
        window = tk.Toplevel(self.root)
        window.title("Подробности записи")
        window.transient(self.root)
        window.resizable(False, False)
        body = ttk.Frame(window, padding=16)
        body.pack(fill="both", expand=True)
        details = (
            ("Пациент", record["patient"]),
            ("ИИН", record["iin"]),
            ("Дата рождения / возраст", f"{record['birth_date']} / {record['age']} лет"),
            ("Телефон", record["phone"]),
            ("Электронная почта", record["email"]),
            ("Специальность", record["specialty"]),
            ("Врач", record["doctor"]),
            ("Дата и время", f"{record['date']} в {record['time']}"),
            ("Тип приёма", record["visit_type"]),
            ("Формат", record["format"]),
            ("Статус", record["status"]),
            ("Жалобы", record["complaints"] or "Не указаны"),
        )
        for row, (label, value) in enumerate(details):
            ttk.Label(body, text=f"{label}:", font=("Segoe UI", 9, "bold")).grid(
                row=row, column=0, sticky="nw", padx=(0, 12), pady=3
            )
            ttk.Label(body, text=value, wraplength=420, justify="left").grid(
                row=row, column=1, sticky="nw", pady=3
            )
        ttk.Button(body, text="Закрыть", command=window.destroy).grid(
            row=len(details), column=0, columnspan=2, pady=(12, 0)
        )

    def _persist_changes(self):
        try:
            save_records(self.csv_path, self.records)
        except (OSError, csv.Error) as error:
            messagebox.showerror(
                "Ошибка сохранения",
                f"Не удалось сохранить изменения:\n{error}",
                parent=self.root,
            )
            self._load_startup_data()
        self.refresh_table()

    def cancel_appointment(self):
        record = self._selected_record()
        if not record:
            return
        if record["status"] == "Отменён":
            messagebox.showinfo("Информация", "Эта запись уже отменена.", parent=self.root)
            return
        record["status"] = "Отменён"
        self._persist_changes()

    def delete_appointment(self):
        record = self._selected_record()
        if not record:
            return
        if not messagebox.askyesno(
            "Подтверждение удаления",
            f"Удалить запись пациента «{record['patient']}»?",
            parent=self.root,
        ):
            return
        self.records.remove(record)
        self._persist_changes()

    def change_status(self):
        record = self._selected_record()
        if not record:
            return
        new_status = self.status_choice_var.get()
        if new_status != "Отменён" and self._has_conflict(
            record["doctor"], record["date"], record["time"], record["id"]
        ):
            messagebox.showwarning(
                "Время занято",
                "Нельзя восстановить запись: это время уже занято у выбранного врача.",
                parent=self.root,
            )
            return
        record["status"] = new_status
        self._persist_changes()

    def _has_conflict(self, doctor, appointment_date, appointment_time, except_id=None):
        return any(
            record["id"] != except_id
            and record["status"] != "Отменён"
            and record["doctor"] == doctor
            and record["date"] == appointment_date
            and record["time"] == appointment_time
            for record in self.records
        )

    def reset_filters(self):
        self.search_var.set("")
        self.doctor_filter_var.set(ALL_FILTER)
        self.date_filter_var.set("")
        self.status_filter_var.set(ALL_FILTER)

    def refresh_table(self):
        if not hasattr(self, "tree"):
            return
        search = self.search_var.get().strip().casefold()
        doctor_filter = self.doctor_filter_var.get()
        date_filter = self.date_filter_var.get().strip()
        status_filter = self.status_filter_var.get()
        visible = []

        for record in self.records:
            if search and search not in record["patient"].casefold() and search not in record["iin"]:
                continue
            if doctor_filter != ALL_FILTER and record["doctor"] != doctor_filter:
                continue
            if date_filter and date_filter not in record["date"]:
                continue
            if status_filter != ALL_FILTER and record["status"] != status_filter:
                continue
            visible.append(record)

        for item in self.tree.get_children():
            self.tree.delete(item)
        for record in visible:
            self.tree.insert(
                "",
                "end",
                iid=record["id"],
                values=(
                    record["patient"],
                    record["doctor"],
                    record["specialty"],
                    record["date"],
                    record["time"],
                    record["format"],
                    record["status"],
                ),
                tags=(record["status"],),
            )
        self.count_label.configure(text=f"Показано: {len(visible)} из {len(self.records)}")


def main():
    root = tk.Tk()
    AppointmentApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
