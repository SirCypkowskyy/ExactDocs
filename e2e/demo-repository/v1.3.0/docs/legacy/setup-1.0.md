# Setting up version 1.0

This page is for version 1.0, which is no longer supported. For a newer release, read the guide in
`docs/guide/`.

Version 1.0 came as a zip file. Unpack it next to your project and add its folder to your import
path.

## Settings

Version 1.0 read its settings from a file called `acme.ini`:

```ini
[acme]
mode = test
timeout = 30
```

Later versions don't read this file.
