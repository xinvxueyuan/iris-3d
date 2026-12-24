// Validate a GLB with a supplied gltf-validator installation.
// Usage: node tools/validate_glb.cjs <validator-module> <glb> <new-report> [--execute]
const fs = require('node:fs');
const path = require('node:path');
const [modulePath, input, output, mode] = process.argv.slice(2);
if (!modulePath || !input || !output || !fs.statSync(input).isFile() || fs.existsSync(output)) {
  throw new Error('Missing input or report already exists');
}
if (mode !== '--execute') {
  process.stdout.write(JSON.stringify({ input, output, action: 'validate and create report' }) + '\n');
  process.exit(0);
}
const validator = require(path.resolve(modulePath));
validator.validateBytes(new Uint8Array(fs.readFileSync(input)), {
  uri: path.basename(input), maxIssues: 1000
}).then(report => {
  fs.writeFileSync(output, JSON.stringify(report, null, 2) + '\n', { flag: 'wx' });
  process.stdout.write(JSON.stringify(report.issues && {
    errors: report.issues.numErrors, warnings: report.issues.numWarnings,
    infos: report.issues.numInfos
  }) + '\n');
  if (report.issues && report.issues.numErrors) process.exitCode = 1;
}).catch(error => { process.stderr.write(String(error) + '\n'); process.exitCode = 1; });
