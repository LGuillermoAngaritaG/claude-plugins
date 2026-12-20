// Run before TypeScript/JSX compilation. A stale or transformed source disables
// the optional trace. No author files or source maps are written by this loader.
module.exports = function (source) {
  const {before, after} = this.getOptions();
  return source === before ? after : source;
};
