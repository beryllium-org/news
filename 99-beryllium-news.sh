#!/usr/bin/sh

case $- in
    *i*)
        if [ -t 0 ] && [ -t 1 ]; then
            /usr/bin/beryllium-news
        fi
        ;;
esac
