# Demo project

Local-only project to develop and try the app (sqlite, media served by Django).

```bash
python demo/manage.py migrate
python demo/manage.py createsuperuser
python demo/manage.py runserver
```

Log in at `/admin/`, then open `/flipbooks/`.

The local `db.sqlite3` created during initial development has a superuser
`admin` with password `admin` (local demo only; `db.sqlite3` is git-ignored).
