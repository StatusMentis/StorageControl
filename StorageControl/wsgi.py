from configManager import ConfigManager
from server import app
import subprocess, logging, shutil, sys, os, pathlib
from sysInterface import SysInterface
from argparse import ArgumentParser

def main():
    arg_parser = ArgumentParser()
    arg_parser.add_argument("-b", "--bind", help="IP address to listen on")
    arg_parser.add_argument("-p", "--port", type=int, help="Port number to listen on")
    arg_parser.add_argument("-f", "--flask", action="store_true",
                            help="Testing utility to run StorageControl on a flask development server instead of gunicorn. Do not use regularly")
    options = arg_parser.parse_args()

    config_ok = SysInterface.loadSystemBinds()
    config_ok = config_ok and ConfigManager.loadLocalConfig()
    if not config_ok:
        logging.error("Could not locate required system dependencies or load configuration. Check that dependencies are installed and /etc/conf/storagecontrol contains a valid workspace with read and write permissions")
        exit(1)

    host = options.bind if options.bind is not None else ConfigManager.getHost()
    port = options.port if options.port is not None else ConfigManager.getPort()

    gunicorn_loc = shutil.which('gunicorn')
    if gunicorn_loc is None:
        venv_loc = pathlib.Path(os.path.join(pathlib.Path(sys.argv[0]).parent, 'gunicorn'))
        if venv_loc.exists():
            gunicorn_loc = venv_loc
        else:
            if options.flask:
                app.run(host=host, port=port)
            else:
                logging.error("Could not locate gunicorn installation. Run with --flask argument to use the much slower builtin flask development server")
    if gunicorn_loc is not None:
        subprocess.run([gunicorn_loc, '-w', '1', '--threads', '2', '-b', host + ":" + str(port), "StorageControl.server:app"])

if __name__ == '__main__':
    main()