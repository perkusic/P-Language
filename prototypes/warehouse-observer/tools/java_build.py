"""Pinned, project-local Maven bootstrap. No system Maven installation required."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "3.9.9"


def maven():
    cache = ROOT / ".tools"
    exe = cache / ("apache-maven-" + VERSION) / "bin" / ("mvn.cmd" if os.name == "nt" else "mvn")
    if not exe.exists():
        cache.mkdir(exist_ok=True)
        name = f"apache-maven-{VERSION}-bin.zip"
        url = f"https://repo.maven.apache.org/maven2/org/apache/maven/apache-maven/{VERSION}/{name}"
        data = urllib.request.urlopen(url, timeout=60).read()
        expected = urllib.request.urlopen(url + ".sha512", timeout=30).read().decode().split()[0]
        if hashlib.sha512(data).hexdigest() != expected:
            raise RuntimeError("Maven download checksum mismatch")
        archive = cache / name
        archive.write_bytes(data)
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                if not (cache / member).resolve().is_relative_to(cache.resolve()):
                    raise RuntimeError("Unexpected archive path")
            z.extractall(cache)
        if os.name != "nt":
            exe.chmod(0o755)
    return exe


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", help="Build/test the package, then run its PObserve JAR on this log")
    parser.add_argument("--spec", choices=["safety", "regulation", "traffic"], default="safety")
    args = parser.parse_args()
    javac = shutil.which("javac")
    if not javac:
        raise SystemExit("Install a JDK 17+ and put javac on PATH")
    check = subprocess.run(["p", "--version"], capture_output=True, text=True)
    if check.returncode or "3.1.0.0" not in check.stdout:
        raise SystemExit("This prototype is validated with P 3.1.0.0; install P 3.1.0")
    env = dict(os.environ, JAVA_HOME=str(Path(javac).resolve().parents[1]))
    cmd = [str(maven()), "-B", "-f", str(ROOT / "observer/pom.xml"),
           "-Dmaven.repo.local=" + str(ROOT / ".tools/m2")]
    cmd += ["package"]
    status = subprocess.call(cmd, env=env)
    if status == 0 and args.log:
        status = subprocess.call([str(Path(javac).with_name("java.exe" if os.name == "nt" else "java")),
                                  "-jar", str(ROOT / "observer/target/warehouse-observer-0.1.0.jar"),
                                  str(Path(args.log).resolve()), args.spec], env=env)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
