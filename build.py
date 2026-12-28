"""Builds a small Go module from the relayer's own source: three crypto files copied unchanged, plus two
functions extracted verbatim (genRandomFactors, KeysService.GenerateEnygmaSharedSecrets). Usage: build.py <relayer>"""
import re, sys, shutil, pathlib
R = pathlib.Path(sys.argv[1]); M = pathlib.Path("mod"); shutil.rmtree(M, ignore_errors=True)
for d in ("cryptography", "withstack", "domain", "test"): (M/d).mkdir(parents=True)
for f in ("enygma_math.go", "mlkem.go", "poseidon.go"): shutil.copy(R/"cryptography"/f, M/"cryptography"/f)
(M/"withstack/w.go").write_text("package withstack\nfunc Wrap(e error) error { return e }\n")   # stack traces only
s = (R/"cts/domain/shared_secret.go").read_text(); i = s.index("type SharedSecret struct"); (M/"domain/shared_secret.go").write_text("package domain\nimport \"math/big\"\n" + s[i:s.index("\n}\n", i) + 3])
def grab(path, start):
    s = (R/path).read_text(); i = s.index(start); return s[i:s.index("\n}\n", i) + 3]
(M/"test/extracted.go").write_text('''package test
import ("fmt"; "log/slog"; "math/big"
 "github.com/raylsnetwork/rayls-sovereign-relayer/cryptography"
 "github.com/raylsnetwork/rayls-sovereign-relayer/domain")
type EnygmaProofService struct{}
type KeysService struct{}
var _ = fmt.Sprint
const poseidonHashRandomSeed = 21
const poseidonHashTagSeed = 12
''' + grab("enygma/service/proof.go", "func (s *EnygmaProofService) genRandomFactors(")
    + grab("cts/service/keys.go", "func (s *KeysService) GenerateEnygmaSharedSecrets(") + grab("cts/service/encrypt.go", "func generateEnygmaMessageTag("))
shutil.copy("privacy_test.go", M/"test/privacy_test.go")
(M/"go.mod").write_text('''module github.com/raylsnetwork/rayls-sovereign-relayer
go 1.24
require (
 github.com/iden3/go-iden3-crypto v0.0.17
 golang.org/x/crypto v0.49.0
 golang.org/x/sys v0.42.0
)
replace golang.org/x/crypto => github.com/golang/crypto v0.49.0
replace golang.org/x/sys => github.com/golang/sys v0.42.0
''')
