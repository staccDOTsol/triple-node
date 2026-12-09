# syntax=docker/dockerfile:1
# The lab target needs a HoloSol image verified for this run. The observer target does not.
ARG HOLOSOL_IMAGE=debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e

FROM debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e AS lab-binaries
ARG TARGETARCH
RUN test "$TARGETARCH" = amd64
ADD --checksum=sha256:a681e4f6ce524c338a105f214613605bac6c33d58c31dc5135bbc02bc458bb6c https://bitcoincore.org/bin/bitcoin-core-29.0/bitcoin-29.0-x86_64-linux-gnu.tar.gz /tmp/btc.tgz
ADD --checksum=sha256:f38b7a89b7b20c0106898b7107b9ba0bb014567d6fe717b5af4a12afd3a2bcfb https://github.com/staccDOTsol/qwencoin/releases/download/node-14/qwencoin-node-linux-x86_64.tar.gz /tmp/qwc.tgz
ADD --checksum=sha256:7c4a87f43afaf667b4c2187af92ebdd27310a24cec113f973e058e3300a76002 https://raw.githubusercontent.com/bitcoin/bitcoin/v29.0/COPYING /out/share/licenses/bitcoin-core/COPYING
ADD --checksum=sha256:c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4 https://raw.githubusercontent.com/staccDOTsol/qwencoin/9768bfe9f72b7a227fcefba5186da83bec319ecf/LICENSE /out/share/licenses/qwencoin/LICENSE
RUN set -eu; mkdir -p /out/bin/btc /out/bin/qwc; \
    tar xzf /tmp/btc.tgz --no-same-owner -C /out/bin/btc --strip-components=2 bitcoin-29.0/bin/bitcoin-cli bitcoin-29.0/bin/bitcoind; \
    tar xzf /tmp/btc.tgz --no-same-owner -C /out/share/licenses/bitcoin-core --strip-components=1 bitcoin-29.0/README.md; \
    tar xzf /tmp/qwc.tgz --no-same-owner -C /out/bin/qwc --strip-components=1; \
    test -s /out/share/licenses/bitcoin-core/COPYING; \
    test -s /out/bin/qwc/lib/LICENSES.txt; \
    chmod a+r /out/share/licenses/bitcoin-core/COPYING /out/share/licenses/qwencoin/LICENSE

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS observer
LABEL org.opencontainers.image.title="Triple Node test-network observer" \
      org.opencontainers.image.description="Read-only Solana Devnet/Testnet/Mainnet observation; does not sign or anchor"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /opt/triple-node
COPY live_probe.py ./
USER 65532:65532
ENTRYPOINT ["python3", "/opt/triple-node/live_probe.py"]
CMD ["--help"]

FROM ${HOLOSOL_IMAGE} AS lab
ARG HOLOSOL_IMAGE
ARG LAB_REVISION=""
LABEL org.opencontainers.image.source="https://github.com/staccDOTsol/triple-node" \
      org.opencontainers.image.revision="${LAB_REVISION}" \
      org.opencontainers.image.base.name="${HOLOSOL_IMAGE}" \
      org.opencontainers.image.licenses="" \
      org.opencontainers.image.title="Triple Node receipt lab" \
      org.opencontainers.image.description="Bitcoin and Qwencoin regtest plus HoloSol local validator; disposable test data only"
USER root
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /opt/triple-node
COPY --from=lab-binaries /out/ ./
COPY lab.py receipt.py live_probe.py ./
RUN test -x /opt/holosol/bin/solana-test-validator && test -s /opt/holosol/LICENSE && command -v python3
COPY --chmod=0555 <<'ENTRYPOINT_SH' /usr/local/bin/triple-node
#!/bin/sh
set -eu
if [ "$#" -eq 0 ] || { [ "$#" -eq 1 ] && [ "$1" = "--regtest" ]; }; then
    # Docker Desktop leaves built-in tunnel devices present but down
    # even with --network none. Refuse an active non-loopback interface.
    test -r /sys/class/net/lo/flags
    for flagfile in /sys/class/net/*/flags; do
        [ "$flagfile" = /sys/class/net/lo/flags ] && continue
        read -r flags < "$flagfile"
        if [ "$((flags & 1))" -ne 0 ]; then
            printf '%s\n' 'Regtest requires Docker --network none.' >&2
            exit 2
        fi
    done
    umask 077
    dir="$(mktemp -d /tmp/triple-node.XXXXXXXX)"
    exec python3 /opt/triple-node/lab.py --work "$dir/run" --holosol-validator /opt/holosol/bin/solana-test-validator
fi
case "$1" in
  --devnet|--testnet|--mainnet|--network) exec python3 /opt/triple-node/live_probe.py "$@" ;;
  -h|--help)
    printf '%s\n' 'Default or --regtest: isolated lab (run with --network none).' \
      '--devnet, --testnet or --mainnet: read-only Solana block observation; explicit network access required.'
    ;;
  *) printf '%s\n' 'Unknown option. Run with --help.' >&2; exit 2 ;;
esac
ENTRYPOINT_SH
USER 65532:65532
ENTRYPOINT ["/usr/local/bin/triple-node"]
CMD []
