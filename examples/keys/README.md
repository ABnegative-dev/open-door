# Example keys

The example packets are signed with the Ed25519 test keys printed in
RFC 8032, section 7.1. Those keys are public knowledge. Anyone can sign with
them, so they protect nothing, and a signature made with one of them shows
nothing about who made it. They are used so that anyone can rebuild the
examples and get the same bytes, without this repository keeping a private key
of its own.

| File | Key in RFC 8032 | Its part in the examples |
|---|---|---|
| `principal.public` | TEST 1 | The person who gives the mandate. Every example mandate is signed with it. |
| `agent-operator.public` | TEST 2 | The operator of the agent. Every example mandate names it as the agent key, and the agent-filed packets are sealed with it. |
| `unlisted.public` | TEST 3 | A key nobody has been told about: no forum lists it and no mandate names it. Example M-06 is sealed with it. |

`trusted-keys.txt` is what a forum's list of accepted keys looks like: one
public key per line. It lists the principal's key and no other.

The secret halves are printed in the RFC. `scripts/example_keys.py` copies
them from there, and `scripts/build_examples.py` uses them to rebuild the
examples.

Never use these keys for a real mandate. To make a key of your own:

```
python -m opendoor keygen --out my-keys
```
