"""Build CraftKit's own challenge plugins: challenges-src/<Name>/ -> challenges/<Name>.jar.

Run from the CraftKit folder:   python tools/build_challenges.py [Name ...]     (no names: all of them)

The first run downloads what compiling needs, into cache/ (both can be fetched again):
    cache/jdk/<major>/          a Java compiler (Eclipse Temurin JDK; the runtimes in runtimes/ can only run Java)
    cache/paper-api/<version>/  a Paper server jar, unpacked without being started: its libraries/ folder holds the
                                plugin API and everything the API itself needs
The plugins are compiled against the oldest Minecraft version they promise to load on (API), so the compiler refuses
anything newer than that.
"""
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from craftkit import engines, java, net, paths  # noqa: E402

SRC = ROOT / "challenges-src"
HELPERS = ("TrackingCompass", "ChallengeCommands", "TornadoCommand")
JDK = 21                    # Minecraft 1.20.5 and newer run on Java 21
API = "1.20.6"              # the last Minecraft version of the oldest line the plugins' api-version (1.20.5) names


def jdk():
    """The folder of a JDK of major version JDK, downloaded on first use."""
    target = paths.CACHE / "jdk" / str(JDK)
    if (target / "bin" / "javac.exe").is_file():
        return target
    assets = net.get_json(f"{java.ADOPTIUM}/assets/latest/{JDK}/hotspot",
                          {"os": "windows", "architecture": "x64", "image_type": "jdk"})
    if not assets:
        sys.exit(f"No JDK {JDK} download was found for Windows")
    pkg = assets[0]["binary"]["package"]
    print(f"Downloading JDK {JDK} ({pkg['size'] // 1048576} MB) ...")
    zip_path = net.download(pkg["link"], target.parent / pkg["name"], sha256=pkg.get("checksum"))
    tmp = target.parent / f"{JDK}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    print("Unpacking it ...")
    try:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp)
        inner = [p for p in tmp.iterdir() if p.is_dir()]           # the zip holds one folder, e.g. jdk-21.0.4+7
        shutil.rmtree(target, ignore_errors=True)
        (inner[0] if len(inner) == 1 else tmp).rename(target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        zip_path.unlink(missing_ok=True)
    if not (target / "bin" / "javac.exe").is_file():
        sys.exit(f"JDK {JDK} unpacked, but javac.exe wasn't in it")
    return target


def api_jars(home):
    """The jars to compile against: what a Paper server for Minecraft API unpacks into its libraries/ folder."""
    d = paths.CACHE / "paper-api" / API
    if not list(d.glob("libraries/io/papermc/paper/paper-api/*/*.jar")):
        got = engines.install("paper", API, d)
        print("Unpacking Paper's libraries ...")
        # patchonly: Paper unpacks its libraries and stops, without starting a server (no world, no eula.txt)
        r = subprocess.run([str(home / "bin" / "java.exe"), "-Dpaperclip.patchonly=true", "-jar", got["launch"]["jar"]],
                           cwd=d, capture_output=True, text=True)
        if r.returncode or not list(d.glob("libraries/io/papermc/paper/paper-api/*/*.jar")):
            sys.exit(f"Paper {API} didn't unpack its libraries:\n{r.stdout[-2000:]}{r.stderr[-2000:]}")
    return sorted(d.glob("libraries/**/*.jar"))


def build(name, home, jars):
    src = SRC / name
    helper = name in HELPERS
    sources = [SRC / f"{name}.java"] if helper else sorted((src / "src").rglob("*.java"))
    if not helper and (not (src / "plugin.yml").is_file() or not sources):
        sys.exit(f"{name}: challenges-src/{name} needs a plugin.yml and src/**/*.java")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        args = tmp / "javac.args"                       # an argument file: the class path is far too long for a command
        args.write_text("\n".join(['-cp', '"' + ";".join(str(j) for j in jars).replace("\\", "/") + '"'] +
                                  ['"' + str(s).replace("\\", "/") + '"' for s in sources]), encoding="utf-8")
        # classfile: Paper's libraries leave out the annotation classes their own class files mention
        r = subprocess.run([str(home / "bin" / "javac.exe"), "--release", str(JDK), "-Xlint:all,-classfile", "-Werror", "-proc:none",
                            "-encoding", "UTF-8", "-d", str(tmp / "classes"), f"@{args}"], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"{name} didn't compile:\n{r.stdout}{r.stderr}")
        if helper:
            shutil.copyfile(tmp / f"classes/craftkit/{name}.class", ROOT / f"craftkit/{name}.class")
            print(f"Built {name}.class for jarpatch")
            return
        paths.CHALLENGES.mkdir(parents=True, exist_ok=True)
        dest = paths.CHALLENGES / f"{name}.jar"
        part = dest.with_name(dest.name + ".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(src / "plugin.yml", "plugin.yml")
            for f in sorted((tmp / "classes").rglob("*.class")):
                z.write(f, f.relative_to(tmp / "classes").as_posix())
        part.replace(dest)
    print(f"Built {dest}  ({dest.stat().st_size} bytes)")


def main():
    names = sys.argv[1:] or [*HELPERS, *sorted(p.name for p in SRC.iterdir() if p.is_dir())]
    home = jdk()
    jars = api_jars(home)
    for name in names:
        build(name, home, jars)


if __name__ == "__main__":
    main()
