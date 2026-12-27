# The ref, live

A tiny project that shows what the GitHub Action of [Touchdown](https://github.com/deepvariance/touchdown) says about a pull request. We make Touchdown, and the mistakes here are made on purpose.

One of the three tests fails from the start: `shows cents`. The open pull requests show the difference that makes:

- One changes only a comment. The ref says **FAILED BEFORE TOO**: do not blame this change.
- One breaks the discount. The ref says **NO GOOD** and names the test that this change broke.
- One repairs the old mistake. The ref says **TOUCHDOWN**.

The whole setup is [one short file](.github/workflows/ref.yml). It needs no model and no key.

On your own computer, after any coding agent changed something:

```sh
npx @deepvariance/touchdown ref
```
