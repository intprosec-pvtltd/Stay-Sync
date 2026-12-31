"""Hash-verified, non-destructive Stay Sync 6050 source overlay. No database or service operations."""
import argparse, hashlib, json, os, pathlib, stat, tempfile, zipfile

def sha(data):
    return hashlib.sha256(data).hexdigest()

def norm(data, text):
    return sha(data.replace(b"\r\n", b"\n") if text else data)

def read(path):
    if path.exists() and not path.is_file():
        raise RuntimeError(f"Not a regular file: {path}")
    return path.read_bytes() if path.is_file() else None

def safe(root, name):
    rel = pathlib.PurePosixPath(name)
    if rel.is_absolute() or not rel.parts or any(p in (".", "..", ".git") or ":" in p or "\\" in p for p in rel.parts):
        raise RuntimeError("Unsafe path: " + name)
    for n in range(1, len(rel.parts)+1):
        if root.joinpath(*rel.parts[:n]).is_symlink():
            raise RuntimeError("Symlink rejected: " + name)
    return root.joinpath(*rel.parts)

def replace(path, data, metadata=None):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".release6050-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        if metadata and os.name == "posix" and os.geteuid() == 0:
            os.chown(temp, metadata["uid"], metadata["gid"])
        os.chmod(temp, metadata["mode"] if metadata else 0o644)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def metadata(path):
    s = path.stat()
    return {"mode":stat.S_IMODE(s.st_mode), "uid":s.st_uid, "gid":s.st_gid}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=pathlib.Path,required=True)
    p.add_argument("--archive",type=pathlib.Path)
    p.add_argument("--sha256")
    p.add_argument("--scope",choices=["all","backend"],default="all")
    p.add_argument("--apply",action="store_true")
    p.add_argument("--rollback",action="store_true")
    p.add_argument("--backup",type=pathlib.Path)
    a=p.parse_args()
    root=a.root.resolve(strict=True)
    backup=a.backup.resolve() if a.backup else None
    if not (root/"backend/main.py").is_file():
        raise SystemExit("Not a Stay Sync source root")
    if backup and (backup==root or root in backup.parents):
        raise SystemExit("Backup must be outside source root")
    if a.rollback:
        if a.apply or not backup:
            raise SystemExit("Rollback requires --backup, without --apply")
        journal=json.loads((backup/"applied_files.json").read_text())
        if journal["root"]!=str(root):
            raise SystemExit("Backup belongs to another source root")
        restore=[]
        for item in journal["files"]:
            target=safe(root,item["path"])
            present=read(target)
            if (sha(present) if present is not None else None)!=item["target_sha256"]:
                raise SystemExit("Rollback refused: source changed: "+item["path"])
            old=read(safe(backup,item["path"])) if item["previous_sha256"] else None
            if (sha(old) if old is not None else None)!=item["previous_sha256"]:
                raise SystemExit("Backup verification failed: "+item["path"])
            restore.append((target,old,item["metadata"],present))
        done=[]
        try:
            for target,old,meta,present in restore:
                replace(target,old,meta);done.append((target,present,meta))
        except BaseException:
            for target,present,meta in reversed(done):
                replace(target,present,meta)
            raise
        print("Code rollback complete; databases untouched.")
        return
    if not a.archive or not a.sha256:
        raise SystemExit("--archive and --sha256 required")
    if sha(a.archive.read_bytes()).lower()!=a.sha256.lower():
        raise SystemExit("Archive SHA256 mismatch")
    ready=[]; conflicts=[]; already=0
    with zipfile.ZipFile(a.archive) as z:
        manifest=json.loads(z.read("manifest.json"))
        if manifest["release"]!=6050 or len({x["path"] for x in manifest["files"]})!=len(manifest["files"]):
            raise SystemExit("Invalid manifest")
        for item in manifest["files"]:
            name=item["path"]
            if a.scope=="backend" and not name.startswith("backend/"):
                continue
            target=safe(root,name)
            data=z.read("files/"+name)
            if sha(data)!=item["target_sha256"]:
                raise SystemExit("Archive member hash mismatch: "+name)
            old=read(target)
            old_norm=norm(old,item["text"]) if old is not None else None
            if old_norm==norm(data,item["text"]):
                already+=1;continue
            if old_norm not in item["accepted"]:
                conflicts.append(name);continue
            ready.append((name,target,data,old,metadata(target) if old is not None else None))
    print(f"Ready: {len(ready)}  Already current: {already}  Conflicts: {len(conflicts)}")
    for name in conflicts:
        print("CONFLICT:",name)
    if conflicts:
        raise SystemExit("Preflight failed. No project files modified.")
    if not a.apply:
        print("Preflight passed. No project files modified.");return
    if not backup or backup.exists():
        raise SystemExit("--backup must name a NEW external directory")
    backup.mkdir(parents=True,mode=0o700)
    records=[]
    for name,target,data,old,meta in ready:
        if old is not None:
            dest=safe(backup,name)
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(old)
        records.append({"path":name,"previous_sha256":sha(old) if old is not None else None,"target_sha256":sha(data),"metadata":meta})
    (backup/"applied_files.json").write_text(json.dumps({"root":str(root),"release":6050,"files":records},indent=2),encoding="utf-8")
    changed=[]
    try:
        for name,target,data,old,meta in ready:
            if read(target)!=old:
                raise RuntimeError("Changed after preflight: "+name)
            replace(target,data,meta)
            changed.append((target,old,meta))
            if sha(target.read_bytes())!=sha(data):
                raise RuntimeError("Verification failed: "+name)
    except BaseException:
        for target,old,meta in reversed(changed):
            replace(target,old,meta)
        raise
    print("Release 6050 source applied and verified. Code backup:",backup)

if __name__=="__main__":
    main()
