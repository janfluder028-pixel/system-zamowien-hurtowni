.PHONY: demo down test e2e

demo:
	sh scripts/compose.sh demo start

down:
	sh scripts/compose.sh demo stop

test:
	sh scripts/compose.sh test test

e2e:
	sh scripts/compose.sh e2e e2e
