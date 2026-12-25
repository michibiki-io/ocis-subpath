ARG OCIS_REPO=https://github.com/owncloud/ocis.git
ARG OCIS_REF=v9.0.0

FROM node:24.15.0-alpine AS source

ARG OCIS_REPO
ARG OCIS_REF

RUN apk add --no-cache bash curl git make \
    && npm install --global pnpm@10.33.3

WORKDIR /src
RUN git clone --depth 1 --branch "${OCIS_REF}" "${OCIS_REPO}" ocis
COPY patches/ /patches/
WORKDIR /src/ocis
RUN for patch in /patches/*.patch; do git apply --3way "$patch"; done

WORKDIR /src/ocis/ocis
RUN make ci-node-generate

FROM golang:1.26.10-alpine3.23 AS build

RUN apk add --no-cache bash build-base git pkgconf vips-dev

ENV GOTOOLCHAIN=local
ENV PATH="/go/bin:/usr/local/go/bin:${PATH}"

COPY --from=source /src/ocis /ocis
WORKDIR /ocis/ocis
RUN GO="$(command -v go)" \
    GOHOSTOS="$(go env GOHOSTOS)" \
    GOHOSTARCH="$(go env GOHOSTARCH)" \
    GOHOSTARM="$(go env GOHOSTARM)" \
    make ci-go-generate build ENABLE_VIPS=true

FROM alpine:3.23.3

ARG BUILD_DATE
ARG VCS_REF

RUN apk add --no-cache attr ca-certificates curl mailcap tree vips \
    && echo 'hosts: files dns' > /etc/nsswitch.conf

LABEL maintainer="Michibiki <dev@michibiki.io>" \
      org.opencontainers.image.title="oCIS subpath patched" \
      org.opencontainers.image.description="ownCloud Infinite Scale with minimal builtin IDP subpath patch" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.created="${BUILD_DATE}" \
      org.opencontainers.image.revision="${VCS_REF}"

ENTRYPOINT ["/usr/bin/ocis"]
CMD ["server"]

COPY --from=build /ocis/ocis/bin/ocis /usr/bin/ocis
