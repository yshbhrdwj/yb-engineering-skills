#!/bin/sh
# Static sweep for design review. Every hit is a candidate to confirm, not a finding.
# Usage: sh sweep-mobile.sh <rn|flutter|swiftui|compose> <path>... [--only NAME] [--all]
# Shows 3 hits per pattern; --all shows every hit, --only filters by pattern name.
# Exit 0: sweep ran. Exit 2: bad input, or the search cannot run.

usage() {
  echo "usage: sweep-mobile.sh <rn|flutter|swiftui|compose> <path>... [--only NAME] [--all]" >&2
  exit 2
}

[ $# -ge 2 ] || usage
stack=$1
shift
only=
limit=3
count=$#
while [ "$count" -gt 0 ]; do
  argument=$1
  shift
  count=$((count - 1))
  case $argument in
    --all) limit=0 ;;
    --only)
      [ "$count" -gt 0 ] || usage
      only=$1
      shift
      count=$((count - 1))
      ;;
    -*) usage ;;
    *)
      [ -e "$argument" ] || { echo "no such path: $argument" >&2; exit 2; }
      set -- "$@" "$argument"
      ;;
  esac
done
[ $# -gt 0 ] || usage

# report NAME HITS: count line, then the hits.
report() {
  name=$1
  hits=$2
  if [ -n "$only" ]; then
    printf '%s' "$name" | grep -qiF -e "$only" || return 0
  fi
  total=$(printf '%s\n' "$hits" | grep -c .)
  echo "== $name: $total"
  [ "$total" -eq 0 ] && return 0
  if [ "$limit" -gt 0 ]; then
    printf '%s\n' "$hits" | head -n "$limit" | cut -c1-200
  else
    printf '%s\n' "$hits" | cut -c1-200
  fi
  [ "$total" -gt 20 ] && echo "   (over 20: report one systemic token or component finding)"
  return 0
}

search() {
  grep -rnHE \
    --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=Pods --exclude-dir=build \
    --exclude-dir=dist --exclude-dir=.expo --exclude-dir=.dart_tool --exclude-dir=.build \
    "$@"
}

# A grep without these options (BusyBox, for example) must fail loudly, not report zero hits.
search -q -e . --include='*.tsx' -- /dev/null
probe=$?
[ "$probe" -le 1 ] || { echo "sweep-mobile.sh: the installed grep cannot run this sweep (exit $probe); run the checks by hand or use GNU grep" >&2; exit 2; }

# sweep NAME ARGS...: run one search and report it; a grep error stops the sweep.
sweep() {
  name=$1
  shift
  hits=$(search "$@")
  status=$?
  [ "$status" -le 1 ] || { echo "sweep-mobile.sh: search failed for \"$name\" (grep exit $status)" >&2; exit 2; }
  report "$name" "$hits"
}

case $stack in
  rn)
    check() {
      name=$1
      pattern=$2
      shift 2
      sweep "$name" --include='*.tsx' --include='*.ts' --include='*.jsx' --include='*.js' -e "$pattern" -- "$@"
    }
    check "Raw color" "#[0-9A-Fa-f]{3,8}['\"]|rgba?\(" "$@"
    check "Raw type, space, shape" "(fontSize|lineHeight|letterSpacing|fontWeight|padding[A-Za-z]*|margin[A-Za-z]*|gap|borderRadius):[[:space:]]*[0-9'\"]" "$@"
    check "Fixed size" "(height|maxHeight|width):[[:space:]]*[0-9]" "$@"
    check "Scaling caps" "allowFontScaling=\{false\}|maxFontSizeMultiplier" "$@"
    check "Truncation" "numberOfLines=" "$@"
    sweep "Theme pinning" --include='*.tsx' --include='*.ts' --include='*.jsx' --include='*.js' --include=app.json --include=app.config.json -e "[Cc]olors?\.light|setColorScheme|userInterfaceStyle['\"]?[[:space:]]*:[[:space:]]*['\"](light|dark)" -- "$@"
    check "Controls" "<(Pressable|Touchable[A-Za-z]*)|onPress=" "$@"
    check "Stateful roles" "(accessibilityRole|role)=\{?['\"](checkbox|switch|radio|tab|togglebutton)['\"]" "$@"
    check "Selection" "selected|isActive|focused" "$@"
    check "Gestures" "Swipeable|Gesture\.(Pan|Fling|LongPress)|onLongPress|PanResponder" "$@"
    check "Loops" "withRepeat|Animated\.loop|iterations:[[:space:]]*-1" "$@"
    check "Reduce motion handling" "ReduceMotion|useReducedMotion|isReduceMotionEnabled" "$@"
    check "Positioned or bottom-pinned" "position:[[:space:]]*['\"]absolute['\"]|bottom:[[:space:]]*0|paddingBottom:[[:space:]]*[0-9]" "$@"
    check "Inset handling" "SafeAreaView|useSafeAreaInsets|KeyboardAvoidingView" "$@"
    check "Number formatting" "toFixed\(|toLocaleString|Intl\.NumberFormat|padStart\(" "$@"
    check "Back" "BackHandler|gestureEnabled:[[:space:]]*false|beforeRemove" "$@"
    check "Inputs" "<TextInput|placeholder=|keyboardType|textContentType|autoComplete" "$@"
    check "Overlays" "<Modal|transparent|onRequestClose|presentation:" "$@"
    check "Icon sets" "@expo/vector-icons|react-native-vector-icons|lucide" "$@"
    check "Centered rows" "alignItems:[[:space:]]*['\"]center['\"]" "$@"
    ;;
  flutter)
    check() {
      name=$1
      pattern=$2
      shift 2
      sweep "$name" --include='*.dart' -e "$pattern" -- "$@"
    }
    check "Raw color" "Color\(0x|Colors\.[a-z]" "$@"
    check "Raw type size" "fontSize:" "$@"
    check "Fixed size" "(height|width):[[:space:]]*[0-9]" "$@"
    check "Scaling caps" "textScaler|textScaleFactor" "$@"
    check "Truncation" "maxLines:|TextOverflow\." "$@"
    check "Theme pinning" "ThemeMode\.(light|dark)" "$@"
    check "Controls" "GestureDetector|InkWell|onPressed:" "$@"
    check "Semantics" "Semantics\(|semanticLabel|tooltip:" "$@"
    check "Gestures" "Dismissible|onLongPress|onHorizontalDrag|onPan" "$@"
    check "Loops" "\.repeat\(" "$@"
    check "Reduce motion handling" "disableAnimations|accessibleNavigation" "$@"
    check "Inset handling" "SafeArea|viewInsets|viewPadding" "$@"
    check "Back" "PopScope|WillPopScope" "$@"
    ;;
  swiftui)
    check() {
      name=$1
      pattern=$2
      shift 2
      sweep "$name" --include='*.swift' -e "$pattern" -- "$@"
    }
    check "Raw color" "Color\(red:|Color\(hex|UIColor\(red:" "$@"
    check "Raw type size" "\.system\(size:" "$@"
    check "Fixed size" "\.frame\([^)]*(height|width):[[:space:]]*[0-9]" "$@"
    check "Scaling caps" "dynamicTypeSize\(" "$@"
    check "Truncation" "lineLimit" "$@"
    check "Theme pinning" "preferredColorScheme" "$@"
    check "Controls" "onTapGesture|Button\(" "$@"
    check "Accessibility labels" "accessibility(Label|Value|Hint|AddTraits|Hidden)" "$@"
    check "Gestures" "onLongPressGesture|DragGesture|swipeActions" "$@"
    check "Loops" "repeatForever" "$@"
    check "Reduce motion handling" "accessibilityReduceMotion" "$@"
    check "Inset handling" "ignoresSafeArea|safeAreaInset" "$@"
    check "Dismissal blocking" "interactiveDismissDisabled|navigationBarBackButtonHidden" "$@"
    ;;
  compose)
    check() {
      name=$1
      pattern=$2
      shift 2
      sweep "$name" --include='*.kt' -e "$pattern" -- "$@"
    }
    check "Raw color" "Color\(0x" "$@"
    check "Raw type size" "fontSize[[:space:]]*=" "$@"
    check "Fixed size" "\.(height|width|size)\([0-9]" "$@"
    check "Truncation" "maxLines" "$@"
    check "Theme pinning" "darkTheme[[:space:]]*=[[:space:]]*(true|false)" "$@"
    check "Controls" "\.clickable|combinedClickable|onClick[[:space:]]*=" "$@"
    check "Unnamed icons and images" "contentDescription[[:space:]]*=[[:space:]]*null" "$@"
    check "Gestures" "detectDragGestures|SwipeToDismiss|onLongClick" "$@"
    check "Loops" "infiniteRepeatable" "$@"
    check "Inset handling" "WindowInsets|safeDrawingPadding|imePadding|systemBarsPadding" "$@"
    check "Back" "BackHandler|PredictiveBackHandler" "$@"
    ;;
  *) usage ;;
esac
exit 0
