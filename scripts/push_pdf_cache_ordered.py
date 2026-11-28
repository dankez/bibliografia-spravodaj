#!/usr/bin/env python3
import os
import sys
import subprocess
import time

REPO_DIR = "/home/dankez/AI-projekty/sss-bibliografia"
CACHE_DIR = os.path.join(REPO_DIR, "data/pdf_cache")
BATCH_MAX_BYTES = 200 * 1024 * 1024  # 200 MB to stay well under GitHub HTTP 408 timeout

def is_spravodaj(filename: str) -> bool:
    fl = filename.lower()
    return "spravodaj" in fl or "sp9" in fl or "_sss" in fl or "jaskyniar" in fl or "kongres" in fl

def get_untracked_cache_files():
    cmd = ["git", "status", "-uall", "--porcelain", "data/pdf_cache/"]
    res = subprocess.check_output(cmd, cwd=REPO_DIR).decode("utf-8")
    files = []
    for line in res.splitlines():
        line = line.strip()
        if not line:
            continue
        rel_path = line.split()[-1]
        full_path = os.path.join(REPO_DIR, rel_path)
        if os.path.isfile(full_path) and not rel_path.endswith(".sh"):
            files.append(rel_path)
    return files

def make_batches(file_list):
    batches = []
    current_batch = []
    current_size = 0
    for f in sorted(file_list):
        sz = os.path.getsize(os.path.join(REPO_DIR, f))
        if current_size + sz > BATCH_MAX_BYTES and current_batch:
            batches.append((current_batch, current_size))
            current_batch = []
            current_size = 0
        current_batch.append(f)
        current_size += sz
    if current_batch:
        batches.append((current_batch, current_size))
    return batches

def push_with_retry(max_retries=3):
    for attempt in range(1, max_retries + 1):
        try:
            print(f"Pushing commit to GitHub (attempt {attempt}/{max_retries})...")
            t0 = time.time()
            subprocess.check_call(["git", "push", "origin", "HEAD"], cwd=REPO_DIR)
            print(f"Pushed successfully in {time.time()-t0:.1f}s")
            return
        except subprocess.CalledProcessError as e:
            print(f"Push failed with error: {e}")
            if attempt < max_retries:
                wait_time = 20 * attempt
                print(f"Waiting {wait_time}s before retrying...")
                time.sleep(wait_time)
            else:
                raise

def main():
    dry_run = "--dry-run" in sys.argv
    files = get_untracked_cache_files()

    non_spravodaj = [f for f in files if not is_spravodaj(os.path.basename(f))]
    spravodaj = [f for f in files if is_spravodaj(os.path.basename(f))]

    ns_batches = make_batches(non_spravodaj)
    sp_batches = make_batches(spravodaj)

    print(f"Total untracked files: {len(files)}")
    print(f"Group 1 (Non-Spravodaj): {len(non_spravodaj)} files in {len(ns_batches)} batches (max {BATCH_MAX_BYTES//(1024*1024)}MB each)")
    print(f"Group 2 (Spravodaj SSS - LAST): {len(spravodaj)} files in {len(sp_batches)} batches (max {BATCH_MAX_BYTES//(1024*1024)}MB each)")

    for i, (b, sz) in enumerate(ns_batches, 1):
        print(f"  [G1 Batch {i}/{len(ns_batches)}] {len(b)} files, {sz/1024/1024:.1f} MB")
    for i, (b, sz) in enumerate(sp_batches, 1):
        print(f"  [G2 Batch {i}/{len(sp_batches)}] {len(b)} files, {sz/1024/1024:.1f} MB")

    if dry_run:
        print("\nDry-run complete.")
        return

    # Execute Group 1
    total_g1 = len(ns_batches)
    for idx, (b, sz) in enumerate(ns_batches, 1):
        print(f"\n==========================================")
        print(f"Stage 1/2: Non-Spravodaj Batch {idx}/{total_g1} ({sz/1024/1024:.1f} MB, {len(b)} files)")
        print(f"==========================================")
        subprocess.check_call(["git", "add"] + b, cwd=REPO_DIR)
        msg = f"chore(data): add pdf_cache non-spravodaj chunk {idx}/{total_g1}"
        subprocess.check_call(["git", "commit", "-m", msg], cwd=REPO_DIR)
        push_with_retry()

    # Execute Group 2 (Spravodaj)
    total_g2 = len(sp_batches)
    for idx, (b, sz) in enumerate(sp_batches, 1):
        print(f"\n==========================================")
        print(f"Stage 2/2: Spravodaj Batch {idx}/{total_g2} ({sz/1024/1024:.1f} MB, {len(b)} files)")
        print(f"==========================================")
        subprocess.check_call(["git", "add"] + b, cwd=REPO_DIR)
        msg = f"chore(data): add pdf_cache spravodaj chunk {idx}/{total_g2}"
        subprocess.check_call(["git", "commit", "-m", msg], cwd=REPO_DIR)
        push_with_retry()

    print("\nALL PDF CACHE BATCHES PUSHED SUCCESSFULLY!")

if __name__ == "__main__":
    main()
