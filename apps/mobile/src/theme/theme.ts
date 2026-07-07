import { Platform } from "react-native";

export const colors = {
  background: "#FFFFFF",
  border: "#DEDBD4",
  card: "#252525",
  danger: "#B84040",
  field: "#EFEFEF",
  muted: "#77756F",
  textDark: "#202020",
  textLight: "#F7F7F4"
} as const;

export const spacing = {
  xs: 4,
  sm: 8,
  md: 10,
  lg: 12,
  xl: 16,
  xxl: 24,
  xxxl: 32
} as const;

export const radius = {
  primary: 8,
  secondary: 12,
  circle: 9999
} as const;

export const borders = {
  xxs: 0.5,
  xs: 1,
  sm: 2,
  md: 4,
  lg: 10
} as const;

export const fontFamily = {
  light: "SpaceGrotesk-Light",
  regular: "SpaceGrotesk-Regular",
  medium: "SpaceGrotesk-Medium",
  semiBold: "SpaceGrotesk-SemiBold",
  bold: "SpaceGrotesk-Bold",
  // Server-formatted content blocks keep their alignment; system mono only.
  mono: Platform.select({ ios: "Menlo", default: "monospace" })
} as const;

export const typography = {
  family: fontFamily,
  sizeMicro: 12,
  sizeSmall: 14,
  sizeBase: 16,
  weightRegular: "400",
  weightMedium: "500",
  weightBold: "700",
  letterSpacing: 0,
  letterSpacingTight: 0
} as const;
