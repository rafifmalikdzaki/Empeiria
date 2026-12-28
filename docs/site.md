# Empeiria product page

[Visit the public walkthrough](https://rafifmalikdzaki.github.io/Empeiria/) or [open event 4](https://rafifmalikdzaki.github.io/Empeiria/#event-4). The [HTML entry point](../site/index.html) and its adjacent assets form the complete page. It works under the repository prefix and does not read the visitor's desktop ledger. No application server, tracking script, hosted font, API key or model is involved.

## Preview and check

Choose **Live preview** to open the generated project. The seven views share the selected event. Try [event 4 in the waterfall](https://rafifmalikdzaki.github.io/Empeiria/#preview-waterfall-4), the [usage dashboard](https://rafifmalikdzaki.github.io/Empeiria/#preview-usage-4) or [citation practice](https://rafifmalikdzaki.github.io/Empeiria/#preview-sandbox-7). The browser teacher answers from the example with local rules. Questions stay in the tab. **Desktop screenshots** opens a separate gallery of native views.

From the repository root, start a local server and open [the preview](http://127.0.0.1:5300/).

```sh
python3 -m http.server --bind 127.0.0.1 --directory site 5300
```

In another terminal, run the checks. The browser tests use the dependencies from [desktop setup](desktop.md#run-from-source) and intercept the production URL with files from the source tree.

```sh
python3 -B -m unittest -v tests.test_site
cd desktop
npm test -- product.spec.ts
```

The Python test checks all eight events, timings and usage reports against the built-in fixture and runs the sample wrapper commands in a temporary home. Browser tests verify keyboard controls, mobile navigation, the evidence viewer, waterfall scale, usage filters, local guide, citation exercise, copying commands, all eight native images, study labels and narrow viewports.

## Publishing boundary

- The public images show the generated inventory example or a sandbox fixture. Never use a personal recording for a screenshot. Check image contents, filenames and embedded metadata. Include the [font notice](../site/OFL.txt) when shipping the embedded typeface.
- Keep links to assets relative. Keep the canonical and sharing URLs on the HTTPS repository path. A new domain or repository name also requires updating the URL tests.
- GitHub Pages serves the root of `gh-pages`. That branch contains only the tree tracked under `site/`, including `.nojekyll`. The application, private ledger, development previews, local installers and benchmark inputs do not belong there. Deployment does not require a custom workflow.
- After a reviewed source change, use a fast-forward commit with the new site tree and the previous `gh-pages` head as its parent. Verify the public assets against the source files and inspect [deployment status](https://docs.github.com/en/rest/pages/pages#get-latest-pages-build). Never force-push the application or deployment history.
