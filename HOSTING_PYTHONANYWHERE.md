# Putting the system online for your testers and supervisor (PythonAnywhere, free account)

Take your time with each step. Screens on the website change now and then, so a button may be named a little
differently. The idea of each step stays the same. Replace **YOURNAME** with your PythonAnywhere username everywhere.

## 1. Make the account
1. Go to https://www.pythonanywhere.com and press **Pricing & signup**, then **Create a Beginner account** (free).
2. Choose your username carefully: your website will be `https://YOURNAME.pythonanywhere.com`.

## 2. Upload the project
1. Open the **Files** tab. Under "Upload a file", upload `qa_system_final.zip`.
2. Open the **Consoles** tab and start a **Bash** console. Type:
   ```
   unzip qa_system_final.zip
   cd qa_system
   ls
   ```
   `ls` must show `manage.py`, `README.md` and `tracker`. If it does not, you are in the wrong folder: `cd` into the folder that has `manage.py`.

## 3. Install what the system needs
In the same console (use the newest Python version that the website offers, for example python3.12):
```
mkvirtualenv qa --python=python3.12
pip install -r requirements.txt
```
Wait until it finishes. Later, when you come back to a console, type `workon qa` first.

## 4. Prepare the database and the tester accounts
Still inside the `qa_system` folder, with `(qa)` showing at the start of the line:
```
python manage.py migrate
python manage.py create_testers --out tester_accounts.csv
python manage.py collectstatic --noinput
```
`create_testers` prints a table with a temporary password for the administrator account (**Admin_Munira_AM**) and
for **tester01 to tester10**. **Copy that table now.** The same table is saved in `tester_accounts.csv`
(Files tab, folder `qa_system`). It also closes the shared demo logins, so nobody can use the well-known demo password.

## 5. Make the website
1. Open the **Web** tab, press **Add a new web app**, then **Next**.
2. Choose **Manual configuration** (not "Django"), then the same Python version as in step 3, then **Next**.
3. On the page that opens, fill in:
   - **Source code:** `/home/YOURNAME/qa_system`
   - **Working directory:** `/home/YOURNAME/qa_system`
   - **Virtualenv:** `/home/YOURNAME/.virtualenvs/qa`
4. Open the **WSGI configuration file** link on that page. Delete everything in it and paste this (change YOURNAME,
   and replace the secret key with any long mix of letters and numbers that you invent and keep to yourself):
   ```python
   import os, sys
   path = "/home/YOURNAME/qa_system"
   if path not in sys.path:
       sys.path.insert(0, path)
   os.environ["QA_DEBUG"] = "0"
   os.environ["QA_SECRET_KEY"] = "PUT-A-LONG-RANDOM-TEXT-OF-YOUR-OWN-HERE-9f3k2j5h6g7d8s"
   os.environ["QA_ALLOWED_HOSTS"] = "YOURNAME.pythonanywhere.com"
   os.environ["QA_CSRF_ORIGINS"] = "https://YOURNAME.pythonanywhere.com"
   os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
   from django.core.wsgi import get_wsgi_application
   application = get_wsgi_application()
   ```
   Press **Save**.
5. Back on the Web tab, switch **Force HTTPS** to on, then press the big green **Reload** button.
6. Open `https://YOURNAME.pythonanywhere.com`. You should see the sign-in page in green and white.

## 6. First sign-in (you)
Sign in as `Admin_Munira_AM` with the temporary password from step 4. The system asks you to choose your own
password, and then you can use the **Users** screen.

## 7. Send the testers their details
Give each tester only their own line from `tester_accounts.csv` (link, username, temporary password) together with
the Tester Guide. Every tester must choose their own password at their first sign-in.

## If something goes wrong
| What you see | What to do |
| --- | --- |
| "Something went wrong" page | Web tab, open the **Error log** link and read the last lines; send them to me |
| `DisallowedHost` in the error log | The name in `QA_ALLOWED_HOSTS` is not exactly `YOURNAME.pythonanywhere.com` |
| "CSRF verification failed" or the sign-in button does nothing | `QA_CSRF_ORIGINS` must be `https://YOURNAME.pythonanywhere.com` (with https), then Reload |
| Page has no colours | In the console: `workon qa`, `cd ~/qa_system`, `python manage.py collectstatic --noinput`, then Reload |
| `ModuleNotFoundError` | The **Virtualenv** path on the Web tab is wrong or `pip install -r requirements.txt` did not finish |
| A tester forgot the password | Sign in as admin, open **Users**, press **Reset password** for that person |

## Keeping it running and tidying up
- On a free account the Web tab shows an expiry date with an **Extend** button. Press it while testing is going on.
- When testing is finished, open **Users** and switch off the tester accounts. Do not load real learner records into this demo.
- For the real launch, use a fresh database: run `python manage.py migrate`, then `python manage.py createsuperuser`,
  then add your 10 real schools (see `REAL_SCHOOLS_TO_ADD.csv`). Do not run `create_testers` or `seed_demo` there.
