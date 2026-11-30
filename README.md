# IT Help Desk

A Django web application for submitting and managing IT support tickets. Users can
create tickets, view their own ticket history, reply to open tickets, and request
AI-generated troubleshooting suggestions. Staff can view and categorize all
tickets, reply, close or reopen tickets, and delete tickets.

## Requirements

- Python compatible with the package versions in `requirements.txt`
- pip
- Internet access for installing packages and the first AI model download

## Set up on Windows

Open PowerShell in the folder containing `manage.py` and run:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python manage.py migrate
```

If PowerShell prevents virtual environment activation, run the commands below
using the environment's Python executable instead:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
```

## Create an account

Create a staff administrator:

```powershell
python manage.py createsuperuser
```

Start the server and go to `http://127.0.0.1:8000/admin/` to log in and create
regular user accounts. The project does not currently provide a public
registration page.

## Run the application

```powershell
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser and log in. The development server
can be stopped with **Ctrl+C**.

If the virtual environment is not activated, use:

```powershell
.\.venv\Scripts\python.exe manage.py runserver
```

## AI features

Ticket classification and troubleshooting suggestions use the
`Qwen/Qwen2.5-0.5B-Instruct` model through Hugging Face Transformers. The model
is downloaded the first time an AI feature is used, so that request may take
longer and requires internet access. Inference runs on the CPU. If the model
cannot be loaded, the application displays an error; standard ticket management
does not require AI suggestions.

## Run tests

With the virtual environment activated:

```powershell
python -m pytest
```

Or, without activating it:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Project layout

- `help_desk/` — Django project settings and root URL configuration.
- `ticket_portal/` — ticket models, views, AI helpers, templates, and tests.
- `db.sqlite3` — local SQLite database, created or updated by migrations.
- `requirements.txt` — Python dependencies.
