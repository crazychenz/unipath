# Builds a minimal image containing only the static unipath binary.
#   scripts/build.sh image            (tags unipath:<version>)
#   docker build --build-arg VERSION=0.1.1 -t unipath .
ARG GO_IMAGE=golang:1.26-bookworm

FROM ${GO_IMAGE} AS build
WORKDIR /src
ENV CGO_ENABLED=0 GOFLAGS=-buildvcs=false
COPY go.mod go.sum ./
RUN go mod download
COPY . .
# VERSION overrides the embedded cmd/unipath/VERSION (scripts/build.sh passes <version>+<sha> for non-release builds).
ARG VERSION=
RUN go build -trimpath -ldflags "-s -w ${VERSION:+-X main.version=${VERSION}}" -o /out/unipath ./cmd/unipath

FROM scratch
COPY --from=build /out/unipath /unipath
ENTRYPOINT ["/unipath"]
CMD ["--help"]
