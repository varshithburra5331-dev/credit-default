# Friend setup guide (Windows): run the Credit Risk Workbench on your own laptop

This project is an **educational demo**. The customers are fictional, the model is trained on the public UCI "Default of Credit Card Clients" dataset (Taiwan, 2005), and the app has **no login**. It must only run on your own laptop.

You need about 30 minutes and an internet connection for the installs.

## Step 1: Install two programs
1. **Python 3.13** from python.org. In the installer, tick **"Add python.exe to PATH"** before you click Install.
2. **MySQL Community Server 8.0** using the MySQL Installer for Windows (choose "Server only", Workbench is optional). When it asks, set a **root password** and write it down. Keep port 3306.

## Step 2: Unzip the project
Unzip it to a folder **without spaces in the path**, for example `C:\credit-app`. Inside it you should see the folders `app`, `db`, `static`, `config` and files such as `requirements.txt`.

## Step 3: Import the database
1. Press the Windows key, type **MySQL 8.0 Command Line Client**, open it and enter your root password.
2. Run these lines, one at a time (each ends with `;`):
   ```
   SOURCE C:/credit-app/db/credit_tracker_full_dump.sql;
   CREATE USER 'credit_app'@'localhost' IDENTIFIED BY 'Credit_App_2026';
   GRANT ALL PRIVILEGES ON credit_tracker.* TO 'credit_app'@'localhost';
   FLUSH PRIVILEGES;
   USE credit_tracker;
   SELECT COUNT(*) FROM customers;
   ```
   Use forward slashes in the path. The last line should show **60**. You may choose another password for `credit_app`: use only letters, numbers and underscores.

## Step 4: Create the `.env` file
1. In `C:\credit-app`, copy `.env.example` and name the copy exactly `.env` (turn on **View, Show, File name extensions** so it is not `.env.txt`).
2. Open it in Notepad and make it look like this, using your own password:
   ```
   DB_HOST=localhost
   DB_PORT=3306
   DB_USER=credit_app
   DB_PASSWORD=Credit_App_2026
   DB_NAME=credit_tracker
   ```
   One setting per line, no spaces around `=`, no quotes.

## Step 5: Create the Python environment
Open **Command Prompt** and run:
```
cd /d C:\credit-app
python -m venv C:\venvs\credit-tracker
C:\venvs\credit-tracker\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
```
This takes a few minutes. The model needs the exact scikit-learn version pinned in `requirements.txt`.

## Step 6: Start the app
```
cd /d C:\credit-app
C:\venvs\credit-tracker\Scripts\python.exe -m uvicorn app.main:app --port 8000
```
Keep that window open, then open:
- `http://127.0.0.1:8000/` for the workbench (search customer `1001`)
- `http://127.0.0.1:8000/docs` to try the API
- `http://127.0.0.1:8000/api/health` should say the model is loaded and the database is connected

Stop the app with **Ctrl + C** in the window.

## Step 7: Study the code (suggested order)
1. `credit_default_notebook.ipynb`: how the model was built (EDA, features, models, tuning, thresholds, cost analysis).
2. `app/services/scoring.py`, `derive.py`, `eligibility.py`, `reasons.py`: how a customer's statements become a risk score, a decision and reason codes.
3. `app/routers/`: the API endpoints.
4. `static/*.html`, `static/js/`: the pages and their `fetch` calls.
5. `db/schema.sql`, `db/seed.py`: the tables and the demo data.
6. `BLUEPRINT.md`, `docs/`: the design and explanations.

## If something goes wrong
| Problem | What to do |
|---|---|
| `pip` fails on scikit-learn | Use Python 3.13 (or tell the owner your Python version). |
| "Application Control policy has blocked this file" | Windows is blocking a library's compiled file. Delete the blocked package's `.pyd` files, or use Anaconda's Python for the environment. |
| MySQL "Access denied" or "Unknown database" | Check `.env` against Step 3 and Step 4, and make sure the Windows service **MySQL80** is running. |
| Page says "Not Found" | Open `/docs`, or use the exact page address, for example `/index.html`. |
| Port 8000 already in use | Add `--port 8001` and use that port in the address. |

**Please do not run `pytest` until the owner says it is safe**, because tests may write into your database.

## Credits
Dataset: Yeh, I-C. (2009). Default of Credit Card Clients. UCI Machine Learning Repository, licence CC BY 4.0. Photos are free stock images (see `static/assets/CREDITS.md`).
