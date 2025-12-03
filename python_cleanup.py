import winreg
import re
import subprocess
import sys
import shutil
import os

def get_python_installs():
    """Get all Python installations from registry"""
    installs = []
    # Check both HKLM and HKCU
    hives = [winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER]
    for hive in hives:
        try:
            key = winreg.OpenKey(hive, r"SOFTWARE\Python\PythonCore")
            i = 0
            while True:
                try:
                    version = winreg.EnumKey(key, i)
                    installs.append((version, hive == winreg.HKEY_CURRENT_USER))
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
        except FileNotFoundError:
            pass
    return installs

def get_install_path(hive, version):
    """Get the install path for a Python version"""
    try:
        key = winreg.OpenKey(hive, fr"SOFTWARE\Python\PythonCore\{version}\InstallPath")
        value, _ = winreg.QueryValueEx(key, "ExecutablePath")
        winreg.CloseKey(key)
        return value
    except FileNotFoundError:
        return None

def get_all_versions():
    """Get list of version tuples"""
    installs = get_python_installs()
    versions = []
    for version, user in installs:
        path = get_install_path(winreg.HKEY_CURRENT_USER if user else winreg.HKEY_LOCAL_MACHINE, version)
        if path:
            version_clean = version.split('t')[0]
            major_minor = tuple(map(int, version_clean.split('.'))) if '.' in version_clean else (int(version_clean), 0)
            versions.append((major_minor, path, version))
    return versions

def get_prod_codes():
    """Get uninstall product codes for Python"""
    codes = {}
    try:
        uninstall_key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")
        i = 0
        while True:
            try:
                subkey = winreg.EnumKey(uninstall_key, i)
                try:
                    subkey_handle = winreg.OpenKey(uninstall_key, subkey)
                    display_name, _ = winreg.QueryValueEx(subkey_handle, "DisplayName")
                    if "Python " in display_name:
                        # Extract version from display name, e.g. Python 3.11.4 Core Interpreter
                        match = re.search(r'Python (\d+\.\d+)', display_name)
                        if match:
                            ver = match.group(1)
                            try:
                                uninstall_string, _ = winreg.QueryValueEx(subkey_handle, "UninstallString")
                                # Ensure it's /X for uninstall
                                uninstall_string = uninstall_string.replace("/I", "/X")
                                codes[ver] = uninstall_string
                            except FileNotFoundError:
                                pass
                        winreg.CloseKey(subkey_handle)
                except FileNotFoundError:
                    pass
                i += 1
            except OSError:
                break
        winreg.CloseKey(uninstall_key)
    except Exception as e:
        print(f"Error getting product codes: {e}")
    return codes

def main():
    print("Python Version Cleanup Script")
    print("=" * 40)
    
    # Get all installed versions
    versions = get_all_versions()
    if not versions:
        print("No Python installations found.")
        return
    
    print(f"Found {len(versions)} Python versions:")
    for major_minor, path, ver in versions:
        print(f"  {ver} at {path}")
    
    # Find latest version
    if versions:
        latest = max(versions, key=lambda x: x[0])
        latest_version_num = latest[0]
        latest_version = latest[2]
        print(f"\nLatest version family: {latest[2]}")

        # Get old versions (older major.minor)
        old_versions = [v for v in versions if v[0] < latest_version_num]
        if not old_versions:
            print("No old versions to remove.")
            return

        print(f"\nOld versions to remove:")
        for _, path, ver in old_versions:
            print(f"  {ver} at {path}")
        
        # Get product codes for removal
        prod_codes = get_prod_codes()

        old_versions_with_codes = []
        for _, path, ver in old_versions:
            if ver in prod_codes:
                cmd = prod_codes[ver]
                install_folder = os.path.dirname(path)  # Get folder from exe path
                old_versions_with_codes.append((ver, cmd, install_folder))
            else:
                print(f"  # Could not find uninstall string for {ver}")

        if not old_versions_with_codes:
            print("\nNo uninstallable old versions found.")
            return

        print("\nThe following older versions will be uninstalled:")
        for ver, cmd, folder in old_versions_with_codes:
            print(f"  {ver}")

        confirm = input("\nAre you sure you want to uninstall these versions? (yes/no): ").strip().lower()
        if confirm not in ['yes', 'y']:
            print("Operation cancelled.")
            return

        print("\nUninstalling...")
        for ver, cmd, folder in old_versions_with_codes:
            print(f"Uninstalling Python {ver}...")
            try:
                # Run with subprocess, msiexec needs admin
                result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=300)
                if result.returncode == 0:
                    print(f"Successfully uninstalled Python {ver}.")
                    # Now try to remove the folder
                    if os.path.exists(folder):
                        try:
                            shutil.rmtree(folder)
                            print(f"Removed folder: {folder}")
                        except Exception as e:
                            print(f"Failed to remove folder {folder}: {str(e)}")
                else:
                    print(f"Failed to uninstall Python {ver}. Error: {result.stderr.strip()}")
            except subprocess.TimeoutExpired:
                print(f"Timeout uninstalling Python {ver}.")
            except Exception as e:
                print(f"Error uninstalling Python {ver}: {str(e)}")

        print("\nCleanup complete.")

if __name__ == "__main__":
    main()
