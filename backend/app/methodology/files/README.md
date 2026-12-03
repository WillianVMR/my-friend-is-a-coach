# Methodologies

One YAML file per methodology, named after the id it holds (`polarized_80_20.yaml`
holds `id: polarized_80_20`). The application reads and checks every file here when
it starts (spec 9), and a file that fails stops the start with a message naming the
file and the field at fault.
