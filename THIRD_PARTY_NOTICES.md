# Third-party notices

The Python package runs on the Python standard library and declares no runtime dependencies. It includes the project's limited decoder and uses FIT field identifiers and encodings. FIT is a protocol from Garmin. For protocol details, see the [Garmin FIT documentation](https://developer.garmin.com/fit/protocol/).

The [Garmin FIT Python SDK](https://github.com/garmin/fit-python-sdk) is governed by its own [FIT Protocol License Agreement](https://github.com/garmin/fit-python-sdk/blob/main/LICENSE.txt). This distribution contains no Garmin SDK, generated SDK profile, or SDK runtime integration. Garmin's protocol documentation describes the on-wire format used by the project's decoder.

Development tools are fetched separately from upstream. The build backend uses [setuptools (MIT)](https://github.com/pypa/setuptools). CI uses [actions/checkout (MIT)](https://github.com/actions/checkout/blob/v4.3.1/LICENSE) and [actions/setup-python (MIT)](https://github.com/actions/setup-python/blob/v5.6.0/LICENSE).
