const React = require("react");
const { View } = require("react-native");

exports.Fit = {
  Contain: "contain"
};

exports.RiveView = function RiveView(props) {
  return React.createElement(View, props);
};

exports.useRive = function useRive() {
  return {
    riveViewRef: null,
    setHybridRef: function setHybridRef() {}
  };
};

exports.useRiveFile = function useRiveFile() {
  return {
    error: null,
    isLoading: false,
    riveFile: null
  };
};
