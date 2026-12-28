cd /home/claude/rwa/canton; rm -f parties.json
export JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64 JAVA_OPTS=-Xmx2200m
./canton-open-source-3.4.11/bin/canton daemon -c canton.conf --bootstrap boot.canton > canton.out 2>&1 < /dev/null & C=$!
trap "kill $C" EXIT
for i in $(seq 1 180); do [ -f parties.json ] && break; sleep 1; done
[ -f parties.json ] || { grep -E "ERROR|rror:" canton.out | head -5; exit 1; }
timeout 200 python3 canton_test.py 2>&1 | tail -32
