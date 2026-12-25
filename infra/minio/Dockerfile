# Build the pinned official source release; do not assume a Docker tag exists for a source release.
FROM golang:1.24.6-alpine3.22 AS build
WORKDIR /src
ENV GOTOOLCHAIN=local
ADD https://github.com/minio/minio/archive/refs/tags/RELEASE.2025-09-07T16-13-09Z.tar.gz /tmp/minio.tar.gz
RUN tar -xzf /tmp/minio.tar.gz --strip-components=1 -C /src \
    && CGO_ENABLED=0 go build -trimpath -o /minio .

FROM alpine:3.22.1
RUN apk add --no-cache ca-certificates
COPY --from=build /minio /usr/local/bin/minio
COPY --from=build /src/LICENSE /licenses/MinIO-LICENSE
LABEL org.opencontainers.image.source="https://github.com/minio/minio" \
      org.opencontainers.image.version="RELEASE.2025-09-07T16-13-09Z"
EXPOSE 9000 9001
ENTRYPOINT ["minio"]
