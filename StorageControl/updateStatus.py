import subprocess, sys

def main():
    updateCmd = ['./MonitorJob/updateStatus.sh']
    for i in range(1, len(sys.argv)):
        updateCmd.append(sys.argv[i])
    subprocess.run(updateCmd)

if __name__ == '__main__':
    main()