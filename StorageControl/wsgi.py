from server import app
import subprocess, logging, shutil, sys, os, pathlib

def main():
    gunicorn_loc = shutil.which('gunicorn')
    if gunicorn_loc is None:
        venv_loc = pathlib.Path(os.path.join(pathlib.Path(sys.argv[0]).parent, 'gunicorn'))
        if venv_loc.exists():
            gunicorn_loc = venv_loc
        else:
            if '--flask' in sys.argv:
                app.run(host='0.0.0.0', port=5001)
            else:
                logging.error("Could not locate gunicorn installation. Run with --flask argument to use the much slower builtin flask development server")
    if gunicorn_loc is not None:
        subprocess.run([gunicorn_loc, '-w', '1', '-b', '0.0.0.0:5001', "StorageControl.server:app"])

if __name__ == '__main__':
    main()