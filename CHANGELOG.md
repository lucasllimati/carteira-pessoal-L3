# Changelog

## [1.10.0](https://github.com/lucasllimati/carteira-pessoal-L3/compare/v1.9.0...v1.10.0) (2026-11-22)


### Features

* two-factor login, per-person data keys, mutation limits and statement timeout ([cb61173](https://github.com/lucasllimati/carteira-pessoal-L3/commit/cb611733cf8aa2d3fe1199222257660eff0ecc10))

## [1.9.0](https://github.com/lucasllimati/carteira-pessoal-L3/compare/v1.8.0...v1.9.0) (2026-11-21)


### Features

* **api:** monthly income tax with DARF and the IRPF report, derived from the ledger ([d2c8251](https://github.com/lucasllimati/carteira-pessoal-L3/commit/d2c8251e51527d289d73148a7aa4a614aa5e73f5))
* monthly income tax with DARF and the IRPF report ([a53f2be](https://github.com/lucasllimati/carteira-pessoal-L3/commit/a53f2becbe39eb3ae8336e2f01c3f74fd956304c))
* **web:** income tax screen with the monthly DARF and the IRPF report ([264feb3](https://github.com/lucasllimati/carteira-pessoal-L3/commit/264feb30250499d65e26231af77236f3bf811c01))


### Bug Fixes

* **api:** tax-validator findings on the income tax engine ([c3d59aa](https://github.com/lucasllimati/carteira-pessoal-L3/commit/c3d59aa764bbff1a9a1389ff652707fd90535bc9))

## [1.8.0](https://github.com/lucasllimati/carteira-pessoal-L3/compare/v1.7.0...v1.8.0) (2026-11-20)


### Features

* dashboard overview with market tape, one positions table and the portfolio advisor ([de0e2c4](https://github.com/lucasllimati/carteira-pessoal-L3/commit/de0e2c4c8578924baa6d6cea7458a043b6a41e49))

## [1.7.0](https://github.com/lucasllimati/carteira-pessoal-L3/compare/v1.6.0...v1.7.0) (2026-11-20)


### Features

* analysis screen, value history from public closes and watchlist ([f33c34e](https://github.com/lucasllimati/carteira-pessoal-L3/commit/f33c34e58156f3967b5ce6f4500bab5d10bc4f34))
* **api:** portfolio value history and the quote against the average cost ([ee3913c](https://github.com/lucasllimati/carteira-pessoal-L3/commit/ee3913cd11aa46c12efb5587a3e59997995a3ca6))
* **api:** watchlist of assets to follow before buying ([fe24817](https://github.com/lucasllimati/carteira-pessoal-L3/commit/fe2481743361b2364b80107c995ccfd85f771b3d))
* **data:** public price history cache without personal data ([d36626c](https://github.com/lucasllimati/carteira-pessoal-L3/commit/d36626c319300c1b97949d0769cc553f0f462c84))
* **web:** analysis screen to decide the next contribution ([0600879](https://github.com/lucasllimati/carteira-pessoal-L3/commit/0600879b75a603f1c3d4be0066920bf55b8d43d9))


### Bug Fixes

* **api:** review findings on the value history, price cache and watchlist ([293340c](https://github.com/lucasllimati/carteira-pessoal-L3/commit/293340c2297c5496c31fbc5e87bb19b49b717129))
* **web:** analysis loading and empty states, 12-month period and totals ([18a0c60](https://github.com/lucasllimati/carteira-pessoal-L3/commit/18a0c608854e6b3d76241ce81bf3ef4b6bdc8159))

## [1.6.0](https://github.com/lucasllimati/carteira-pessoal-L3/compare/v1.5.0...v1.6.0) (2026-11-19)


### Features

* **api:** ceiling price, result with income and the two-level contribution plan ([19f5714](https://github.com/lucasllimati/carteira-pessoal-L3/commit/19f5714755924197eb2f7e8c8b12dcd6005d50af))
* ceiling price, result with income and rebalancing per asset ([b96cc9a](https://github.com/lucasllimati/carteira-pessoal-L3/commit/b96cc9a853e14137c94bf190f16915aa16f6127a))
* **data:** user asset settings for the ceiling price and ticker targets ([030a103](https://github.com/lucasllimati/carteira-pessoal-L3/commit/030a103760db05e468289ef1c470d96ef017a1ac))
* **domain:** return with income, ceiling price gap, Bazin and ticker-level split ([86a72dd](https://github.com/lucasllimati/carteira-pessoal-L3/commit/86a72dd492d39d87e0c455ce925131705529a859))
* **web:** result with income, ceiling price and rebalancing per asset ([9476aaf](https://github.com/lucasllimati/carteira-pessoal-L3/commit/9476aaf8e6201860ccfe3968f648f979d69a828a))


### Bug Fixes

* **api:** review findings on ceiling price, income and the two-level plan ([4aa693f](https://github.com/lucasllimati/carteira-pessoal-L3/commit/4aa693fb9fe22e9a85a7fd2faf19ba8c82375d9b))
* audit the cleanup of asset settings that left the history ([b13a1cb](https://github.com/lucasllimati/carteira-pessoal-L3/commit/b13a1cbc431a467346b2260f77f0522ce7ec6604))
* **web:** warn when ticker targets stop adding up and explain the plan split ([cabe788](https://github.com/lucasllimati/carteira-pessoal-L3/commit/cabe78811ee7790b6fe6d60ba08d9b236a3bf270))

## [1.5.0](https://github.com/lucasllimati/carteira-pessoal-L3/compare/v1.4.0...v1.5.0) (2026-11-19)


### Features

* **api:** CDI from the Central Bank to compare fixed income and the reserve ([0713c74](https://github.com/lucasllimati/carteira-pessoal-L3/commit/0713c749196823a9ea58bd66bf65a5a2c0031e19))
* **domain:** valuation periods and comparison with the CDI of the same days ([4a103ef](https://github.com/lucasllimati/carteira-pessoal-L3/commit/4a103efa4730c250e9999f6d4bb27131ec388594))
* fixed income and others, emergency reserve and the full B3 statement import ([dccbf39](https://github.com/lucasllimati/carteira-pessoal-L3/commit/dccbf3951dd5eaa8b1ba6d8a0e68698bb7f85b6d))
* reserve and fixed income compared with the CDI, and stale balance reminder ([1fedf4c](https://github.com/lucasllimati/carteira-pessoal-L3/commit/1fedf4c78e00d02e8f06fd32c4bc812348d48a9d))
* **web:** reserve and fixed income compared with the CDI, and stale balance reminder ([b3540d8](https://github.com/lucasllimati/carteira-pessoal-L3/commit/b3540d8c525c1af5b2be472efd37bde3df002dd2))


### Bug Fixes

* **domain:** opening balance, unknown capital and a budget for the tolerant import ([d4a304a](https://github.com/lucasllimati/carteira-pessoal-L3/commit/d4a304aa0d16278cba80211f46fc0a48aba4b7b9))
* **import:** statement direction, source matching by sum and trading date, safer inputs ([fc30168](https://github.com/lucasllimati/carteira-pessoal-L3/commit/fc3016899004833f2991bb585de7926add90f124))
* **web:** rejected lines, pending cost on sales, hidden values and undo guidance ([7aafab2](https://github.com/lucasllimati/carteira-pessoal-L3/commit/7aafab21ccbb2d4948085a85e7fc3ed61cc23ace))

## [1.4.0](https://github.com/lucasllimati/carteira-pessoal-L3/compare/v1.3.0...v1.4.0) (2026-11-17)


### Features

* investment hub (manual entries, income, classes with targets, history, audit) ([fd10d2e](https://github.com/lucasllimati/carteira-pessoal-L3/commit/fd10d2e01c3af3a67d8630024653cf7feeee0aa8))
* **web:** entries, income, classes with targets and charts ([4b98ccf](https://github.com/lucasllimati/carteira-pessoal-L3/commit/4b98ccfafc38b6a7cdde15f113751560d05fbf8d))
* **web:** show/hide password toggle and Caps Lock warning ([d7cea06](https://github.com/lucasllimati/carteira-pessoal-L3/commit/d7cea06b9b472a0869fada1f324fc06fce0c5e1d))


### Bug Fixes

* address the security audit and code review of the investment hub ([7582baa](https://github.com/lucasllimati/carteira-pessoal-L3/commit/7582baac53d2615c4ff55d15f743474fc7564611))

## [1.3.0](https://github.com/lucasllimati/carteira-pessoal-L3/compare/v1.2.0...v1.3.0) (2026-11-16)


### Features

* LGPD account controls (export, delete account, sign out other devices) ([7845fd9](https://github.com/lucasllimati/carteira-pessoal-L3/commit/7845fd995f839d248f90421aae19f892952567a2))
* **web:** "mata e ipê" visual identity and a less generic layout ([58909e5](https://github.com/lucasllimati/carteira-pessoal-L3/commit/58909e55c9756dae98631c1fabd60a972d11844f))
* **web:** visual identity "mata e ipê" and a less generic layout ([1d14d93](https://github.com/lucasllimati/carteira-pessoal-L3/commit/1d14d9380af23ba1b2209b574b88590a13b70188))

## [1.2.0](https://github.com/lucasllimati/carteira-pessoal-L3/compare/v1.1.0...v1.2.0) (2026-11-16)


### Features

* **web:** handle an unavailable server without misleading screens ([2bd9c06](https://github.com/lucasllimati/carteira-pessoal-L3/commit/2bd9c06d0293429eb934e7ba00c9e079268bbee7))
* **web:** handle an unavailable server without misleading screens ([715c6e0](https://github.com/lucasllimati/carteira-pessoal-L3/commit/715c6e0577c0b9d863be5a72a48640a6364bb091))


### Bug Fixes

* stop sign-up from hanging when the database is unreachable ([a32fa2c](https://github.com/lucasllimati/carteira-pessoal-L3/commit/a32fa2c4b1aafc4fb1f118fd949ce0b2a1f611cc))

## [1.1.0](https://github.com/lucasllimati/carteira-pessoal-L3/compare/v1.0.0...v1.1.0) (2026-11-16)


### Features

* **web:** sign in and use the saved portfolio ([b1abd99](https://github.com/lucasllimati/carteira-pessoal-L3/commit/b1abd9957ba2dcb71e5761ab93f0436e512d699d))
* **web:** sign in and use the saved portfolio ([5bfb008](https://github.com/lucasllimati/carteira-pessoal-L3/commit/5bfb00890380d480ce2a88f4fecc6dab4b8bf513))

## 1.0.0 (2026-11-16)


### Features

* **api:** expose allocation weights and estimated net worth ([6884982](https://github.com/lucasllimati/carteira-pessoal-L3/commit/68849827d52c86af91972551cfb72d7eb97ff5c2))
* **api:** persist portfolio with login, idempotent imports and isolation ([ec63565](https://github.com/lucasllimati/carteira-pessoal-L3/commit/ec6356514dfd47ae7ae45fa336bdc08fe9a79cc2))
* **api:** preview portfolio from csv template or b3 negotiation excel ([523d391](https://github.com/lucasllimati/carteira-pessoal-L3/commit/523d391421c76c91ee2d4609106169d2df3bde32))
* **api:** saved portfolio with login, idempotent imports and isolation ([9fb1ba6](https://github.com/lucasllimati/carteira-pessoal-L3/commit/9fb1ba652f0734c172ac0edf74e7d7cdf3c45149))
* **api:** value positions at market price with opt-in quotes ([05ab92d](https://github.com/lucasllimati/carteira-pessoal-L3/commit/05ab92dd65f3405cc34e1c46122a26e947125379))
* **domain:** add money, ledger entries and position engine ([4593887](https://github.com/lucasllimati/carteira-pessoal-L3/commit/459388711e1bf62188e93c8825dc88470e6299c5))
* **domain:** money, ledger entries and position engine ([f766e29](https://github.com/lucasllimati/carteira-pessoal-L3/commit/f766e29c79a75e0935a7423e21ce8228f9fc50b1))
* market value and returns with opt-in quotes ([0636990](https://github.com/lucasllimati/carteira-pessoal-L3/commit/063699028bce04010e7300c3811d2414c9ef32b4))
* portfolio preview from csv template or b3 excel ([5db3583](https://github.com/lucasllimati/carteira-pessoal-L3/commit/5db35833d4b3317ac76146fec49561b4c262f986))
* **web:** add "minha carteira" screen with file upload ([c3a0bf4](https://github.com/lucasllimati/carteira-pessoal-L3/commit/c3a0bf49b9c53e9d8e9b5bf74bad06b02137f02e))
* **web:** app navigation, overview and allocation ([bdcab4f](https://github.com/lucasllimati/carteira-pessoal-L3/commit/bdcab4fdd93ec62939a3e65c48f179ed45373be2))
* **web:** redesign app with navigation, overview and allocation ([f5b9f49](https://github.com/lucasllimati/carteira-pessoal-L3/commit/f5b9f49cb3f36c5c1e4f33cde66515974d99a57f))
* **web:** show market value and returns with opt-in quotes ([faeec56](https://github.com/lucasllimati/carteira-pessoal-L3/commit/faeec56cd4f55c2f6d9e84b29db8299fad75adaa))


### Bug Fixes

* **api:** apply debian security updates in runtime image ([2951b35](https://github.com/lucasllimati/carteira-pessoal-L3/commit/2951b3558a59071547504b0c2d8d90c5f434b84f))
* **api:** bound and validate market quotes, add csrf guard ([876db06](https://github.com/lucasllimati/carteira-pessoal-L3/commit/876db0610aa0865df138d2434126c8976c25d726))
* **api:** fail fast on weak secrets, hide docs and redact tracebacks ([fd55b0a](https://github.com/lucasllimati/carteira-pessoal-L3/commit/fd55b0a6c2bfee0720e65a31f0fd9ba404778ed1))
* **api:** harden file upload against oversized and hostile files ([fa17646](https://github.com/lucasllimati/carteira-pessoal-L3/commit/fa176462f0f1a8f1292d12aa9ce8fe037c898cb0))
* **api:** harden login and imports after security review ([cc1a79a](https://github.com/lucasllimati/carteira-pessoal-L3/commit/cc1a79abf6d76d2180ec30aa5ed105631777ca54))
* **ci:** repair security workflow and pin actions by commit sha ([fdf230c](https://github.com/lucasllimati/carteira-pessoal-L3/commit/fdf230cbd3779266d37d0eeaf0da88c8103c39be))
* **claude:** run prettier through node in the format hook ([95152bc](https://github.com/lucasllimati/carteira-pessoal-L3/commit/95152bcfad2ec63897969d842a0967027ce0caf5))
* **domain:** make splits exact and position results order-independent ([5fe9f26](https://github.com/lucasllimati/carteira-pessoal-L3/commit/5fe9f262c0cd7a50251d787e6a68f1974d175247))
* **security:** apply security review hardening and pin images ([7b412ea](https://github.com/lucasllimati/carteira-pessoal-L3/commit/7b412ea91547b03db3f20325e68a4a6a02afcb9f))
* **security:** pin actions to commit shas and harden hook and image ([0b99273](https://github.com/lucasllimati/carteira-pessoal-L3/commit/0b9927306b726ffac323d06d66b1d170530d5f7a))
