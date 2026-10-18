# Android Releases

This folder contains the installable Google Cloud Vision version of the app,
retained outside Flutter's generated `build/` directory.

| Folder | Purpose |
| --- | --- |
| `current/` | Latest APK intended for installation and demonstration |

Current demonstration build:

`current/herewego-1.1.0-cloud-vision-arm64.apk`

The filename records the app version, Google Cloud Vision integration, and
target architecture. Older pre-Cloud-Vision APKs are not retained because they
could cause the wrong scanning implementation to be installed during testing.
