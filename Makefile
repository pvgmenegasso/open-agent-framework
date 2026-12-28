include make/*.mk
.PHONY: clean all compose.dev.yaml compose.yaml


CONTAINERFILE := Containerfile
VERSION_FILE := version

all: compose.dev.yaml

compose.dev.yaml:
	podman compose -f compose.dev.yaml up
compose.yaml: ${CONTAINERFILE}
	podman compose up -d
	podman compose logs -f

clean:
	podman compose down
	podman compose rm
