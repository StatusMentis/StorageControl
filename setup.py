from setuptools import setup, find_packages
from setuptools.command.install import install
import shutil

class PostInstBehavior(install):
    def copyPostInst(self):
        install.run(self)
        shutil.copyfile("./debian/postinst", "./debian/storagecontrol/DEBIAN/postinst")
        shutil.copyfile("./debian/prerm", "./debian/storagecontrol/DEBIAN/prerm")

setup(
    name='storagecontrol',
    version='0.1',
    packages=find_packages(),
    install_requires=[
        'Flask>=2.0.0',
        'gunicorn>=22.0.0',
        'python-dateutil>=2.9.0.post0',
        'pycryptodome>=3.20.0',
        'python-daemon>=2.0.0',
        'psycopg>=3.0.0'
    ],
    entry_points={
        'console_scripts': [
            'StorageControlServe = StorageControl.wsgi:main',
            'StorageControlUpdate = StorageControl.updateStatus:main',
            'StorageControlBackup = StorageControl.backupDaemon:main'
        ],
    },
    include_package_data=True,
    package_data={'StorageControl':['StorageControl/templates/*', 'StorageControl/templates/statusComponents/*', 'StorageControl/templates/chronoBrowserComponents/*', 'StorageControl/static/*', 'StorageControl/templates/backupComponents/*']},
    cmdclass={'install': PostInstBehavior}
)