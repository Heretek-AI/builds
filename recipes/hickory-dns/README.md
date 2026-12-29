# Hickory DNS, ready to run

[Hickory DNS](https://github.com/hickory-dns/hickory-dns) is a DNS server written in Rust. The project itself only publishes source code; this is the server, compiled, with nothing else to install.

## Try it

```sh
./bin/hickory-dns -c named.toml -z .
```

It answers on this machine only, on port 5300, and passes questions on to Quad9. From another terminal:

```sh
dig @127.0.0.1 -p 5300 example.com
```

## Use it on your network

Edit `named.toml`. Set `listen_addrs_ipv4` to your machine's address and `listen_port` to 53, then check the file and start the server as root:

```sh
./bin/hickory-dns --validate -c named.toml -z .
sudo ./bin/hickory-dns -c named.toml -z .
```

Hickory DNS's [example settings](https://github.com/hickory-dns/hickory-dns/tree/main/tests/test-data/test_configs) show how to serve your own names. Keep your settings outside this folder, so they survive when you replace it with a newer download.

`build.json` says exactly which source code this was made from.
