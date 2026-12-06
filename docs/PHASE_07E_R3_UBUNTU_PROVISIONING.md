# Phase 07E-R3 dedicated Ubuntu qualification

## Provision the separate host

- Use a dedicated Ubuntu 24.04 LTS machine with four reserved logical CPUs and at least 12 GiB usable RAM. A 16 GiB allocation leaves room for kernel reservations. Select four online, non-shared CPU IDs. Stop unrelated scheduled jobs or use a machine dedicated to qualification. Preserve host swap settings.
- Install native Docker Engine with cgroup v2. On a fresh Ubuntu 24.04 host using Ubuntu's Docker package, install the tools below. If the host already has Docker Engine from another supported package source, retain that installation. Use an operator authorized to manage the local Docker Engine. Docker membership grants control of the host.
- Put Docker data and the evidence/scratch directory on local storage. Allow at least 40 GiB free on each backing filesystem and isolate the qualification with dedicated storage or a fixed quota. When both share one filesystem, size for concurrent image builds, scratch and retained evidence. Record the device or volume type, mount options, capacity, throughput characterization and competing I/O in the operator record. Use a short evidence path for the private Unix socket.
- Allow the dedicated host to reach the pinned Docker base images and the Python, Ubuntu, npm and Playwright package sources used by the existing Dockerfiles. The source package includes tracked Git objects, including the baseline. It requires neither a GitHub login nor access to the retained WSL dashboard during execution.

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates docker.io git openssl python3
sudo systemctl enable --now docker
sudo usermod -aG docker "$(id -un)"
```

Start a fresh login as the nonroot operator after the group change. Configure any dedicated filesystem mounts before creating `/data/muk-evidence`. Run the checks below as that operator.

```bash
sudo install -d -m 0700 -o "$(id -un)" -g "$(id -gn)" /data/muk-evidence
uname -sr
lscpu -e=CPU,ONLINE
free -h
docker info --format '{{.OSType}} {{.CgroupVersion}} {{.NCPU}} {{.MemTotal}} {{.DockerRootDir}}'
findmnt -T /data/muk-evidence
df -h /data/muk-evidence
```

## Export and open the exact source package

Run the export command in the committed candidate checkout on the development machine. Transfer the resulting directory and communicate the expected commit and the `SHA256SUMS` digest independently. The export contains the committed Git branch ancestry, a package manifest, these instructions and a checksum file. Untracked local environment files, databases and credentials are outside the bundle.

```bash
candidate=$(git rev-parse HEAD)
python3 scripts/package-linux-qualification.py --commit "$candidate" --output /tmp/muk-r3-source
sha256sum /tmp/muk-r3-source/SHA256SUMS
```

On Ubuntu, compare the received digest and commit with the separately recorded values before executing the source. Replace `EXPECTED_CANDIDATE_SHA` with the full delivered SHA.

```bash
package=/path/to/muk-r3-source
candidate=EXPECTED_CANDIDATE_SHA
sha256sum "$package/SHA256SUMS"
(cd "$package" && sha256sum --strict --check SHA256SUMS)
git clone --no-checkout "$package/source.bundle" muk-r3-qualification
cd muk-r3-qualification
git bundle verify "$package/source.bundle"
git switch --detach "$candidate"
test "$(git rev-parse HEAD)" = "$candidate"
git status --porcelain
```

Use a clean checkout. Run the batch commands with the chosen CPU set. A preflight failure is actionable infrastructure evidence. Resolve the reported allocation problem before running the workload.

```bash
cpus=0-3
evidence=/data/muk-evidence
python3 scripts/qualify-linux-performance.py --commit "$candidate" --cpuset "$cpus" --evidence-root "$evidence" --preflight
python3 scripts/qualify-linux-performance.py --commit "$candidate" --cpuset "$cpus" --evidence-root "$evidence"
python3 scripts/qualify-linux-performance.py --commit "$candidate" --cpuset "$cpus" --evidence-root "$evidence" --compare
```

Run the default suite and the alternating comparison sequentially. The two hour-long workloads execute independently. Allow more than two hours for the suite, plus image builds, setup, the shorter arms and the comparison. Record the host allocation, exclusivity, disk and operator timestamps separately from the hashed output.

## Collect and verify evidence

The runner prints one output directory per invocation. Preserve every directory, including preflights, failures and interruptions. Keep the package and the exact candidate SHA with the review record. Copy the full output directories to restricted qualification storage. Check each `SHA256SUMS` and verify the full suite from the matching source checkout.

```bash
bundle=/data/muk-evidence/EXACT-FULL-SUITE-DIRECTORY
(cd "$bundle" && sha256sum --strict --check SHA256SUMS)
python3 scripts/qualify-linux-performance.py --commit "$candidate" --verify "$bundle"
```

The verifier compares source and workload fingerprints to the exact Git object, validates the measured Python and npm dependency inventories, Node and PostgreSQL runtime versions and image IDs, and checks the hardware, cgroup allocations, report populations, gates and evidence hashes. Compare the alternating runs and document residual risks separately. Keep the fourteen exact-SHA hosted workflow links and conclusions in the release review. Lightweight development results and hosted workflows have separate provenance. Phase 07F remains blocked until the dedicated suite and remaining release gates pass.
