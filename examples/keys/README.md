# Example key. It protects nothing.

`example-mandate-key.private` is the private half of an Ed25519 key pair, and
it is published here **on purpose**. It exists so that anyone can rebuild the
signed example packets and get the same bytes. Anyone can sign anything with
it, so a signature made with it proves nothing.

Never use it for a real mandate. To make a key of your own:

```
python -m opendoor keygen --out my-keys
```

`trusted-keys.txt` is what a forum's list of accepted keys looks like: one
public key per line. It lists the example public key.
