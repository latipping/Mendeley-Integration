"""Check newly published commits for private email addresses and a known hostname."""
import hashlib
import os
import re
import subprocess
import sys

EMAIL = re.compile(rb'[\w.+-]+@[\w.-]+\.[a-z]{2,}', re.I)
HOST = re.compile(rb'(?<![\w.-])[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev\b', re.I)
PRIVATE_HOST_HASH = '71ab0dc244f2a65281d820e1f97c1611a26f558c4388b8073050cfb4e6ece4b4'


def git(*args):
    return subprocess.check_output(['git', *args])


def private_email(address):
    address = address.lower()
    return not (
        address.endswith(b'@users.noreply.github.com')
        or address == b'noreply@github.com'
    )


def contains_personal_information(data):
    if any(private_email(match[0]) for match in EMAIL.finditer(data)):
        return True
    return any(
        hashlib.sha256(match[0].lower()).hexdigest() == PRIVATE_HOST_HASH
        for match in HOST.finditer(data)
    )


def check(base, head):
    revisions = [head]
    if base and set(base) != {'0'}:
        try:
            git('cat-file', '-e', base + '^{commit}')
        except subprocess.CalledProcessError:
            subprocess.run(['git', 'fetch', '--no-tags', 'origin', base], check=True)
        revisions.append('^' + base)
    found = False
    scanned = set()
    for commit in git('rev-list', *revisions).decode().splitlines():
        metadata = git('show', '-s', '--format=%ae%n%ce%n%B', commit)
        if contains_personal_information(metadata):
            print(f'Possible personal information in metadata for {commit}.')
            found = True
        paths = git('diff-tree', '--root', '-m', '-r', '--no-commit-id',
                    '--diff-filter=ACMRT', '--name-only', '-z', commit)
        for path in set(paths.split(b'\0')) - {b''}:
            obj = os.fsencode(commit) + b':' + path
            oid = git('rev-parse', obj).strip()
            if oid in scanned or git('cat-file', '-t', oid).strip() != b'blob':
                continue
            scanned.add(oid)
            if contains_personal_information(git('cat-file', 'blob', oid)):
                # Avoid printing file content or names into public logs.
                print(f'Possible personal information in file object {oid.decode()} ({commit}).')
                found = True
    return int(found)


if __name__ == '__main__':
    sys.exit(check(*sys.argv[1:]))
