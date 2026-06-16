export const colors = {
  background: "#FFFFFF",
  border: "#D7DCE2",
  card: "#3F454D",
  danger: "#C43E4A",
  textDark: "#4B535C",
  textLight: "#F7F8FA"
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
  primary: 5,
  secondary: 20,
  pill: 28.5,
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
  bold: "SpaceGrotesk-Bold"
} as const;

export const typography = {
  family: fontFamily,
  sizeMicro: 12,
  sizeSmall: 14,
  sizeBase: 16,
  weightRegular: "400",
  weightMedium: "500",
  weightBold: "700",
  letterSpacing: 1,
  letterSpacingTight: 0.5
} as const;
