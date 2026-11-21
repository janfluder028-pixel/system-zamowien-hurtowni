.PHONY: demo down test

demo:
	sh scripts/compose.sh demo start

down:
	sh scripts/compose.sh demo stop

test:
	sh scripts/compose.sh test test
