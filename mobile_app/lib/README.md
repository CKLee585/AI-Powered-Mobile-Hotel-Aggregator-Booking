# Flutter Source Map

Flutter source is organized by feature, with shared configuration kept small.

| Path | Responsibility |
| --- | --- |
| `main.dart` | Starts the application |
| `app/app.dart` | Builds the root app and selects repository implementations |
| `core/config/` | API address and mock/remote runtime settings |
| `core/theme/` | Shared colors, typography, and Material theme |
| `features/search/domain/` | Hotel candidate model and repository contract |
| `features/search/data/` | Local catalogue and FastAPI text-search implementations |
| `features/search/presentation/` | Discovery, filters, and text-search interface |
| `features/camera/domain/` | Image-search repository contract |
| `features/camera/data/` | FastAPI and Google Cloud Vision request adapter |
| `features/camera/presentation/` | Camera, gallery, loading, and error interface |
| `features/candidates/presentation/` | Top-three candidate confirmation interface |
| `features/hotel/presentation/` | Confirmed hotel overview interface |

The presentation layer may depend on domain contracts. Data implementations
also implement those contracts. Domain files should remain independent of
Flutter widgets and HTTP details so ranking sources can be replaced safely.
