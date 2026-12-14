#!/usr/bin/env bash

PROGNAME="${0##*/}"

SVABENCH_TEST_DESIGN_URL="https://github.com/deebakkarthi/svabench_test_designs.git"
TARGET_DIR="bench"

errecho() {
	1>&2 echo $@
}

usage() {
	cat <<EOF
usage: $PROGNAME [-h | -f]
  -h	Print this help message
  -f	Overwrite existing bench/ directory
EOF
}

while getopts "hf" opts; do
	case $opts in
		h)
			usage
			exit 0
			;;
		f)
			overwrite_flag=true
			;;
		*)
			usage
			exit 1
			;;
	esac
done

shift $(($OPTIND -1))

if [[ -d "$TARGET_DIR" && -n $(ls -A "$TARGET_DIR") ]];then
	if [[ "$overwrite_flag" == true ]]; then
		rm -rf "$TARGET_DIR"
	else
		errecho "$PROGNAME: $TARGET_DIR is not empty. Use -f to overwrite it"
		exit 1
	fi
fi

git clone --depth 1 "$SVABENCH_TEST_DESIGN_URL" "$TARGET_DIR"
# Remove all the folders except bench/
find bench/ -depth -maxdepth 1  -type d ! -name bench -exec rm -rf {} \;
# Remove all the files
find bench/ -depth -maxdepth 1  -type f -exec rm -rf {} \;
# Move everything to the parent dir
mv bench/bench/* bench/
rm -rf bench/bench
