#!/usr/bin/env sh
# Write bench.env with random credentials that exist only on this machine. Never commit bench.env.
set -eu
out="${1:-bench.env}"
if [ -e "$out" ]; then echo "$out exists; leaving it alone" >&2; exit 0; fi
rnd() { python3 -c "import secrets;print(secrets.token_hex($1))"; }
umask 077
cat > "$out" <<EOT
MINIO_ROOT_USER=bench$(rnd 4)
MINIO_ROOT_PASSWORD=$(rnd 20)
AWS_ACCESS_KEY_ID=$(rnd 10)
AWS_SECRET_ACCESS_KEY=$(rnd 20)
BOPTEST_TEST_KEY=$(rnd 16)
BOPTEST_TEST_PRIVILEGED_KEY=$(rnd 16)
EOT
echo "wrote $out"
