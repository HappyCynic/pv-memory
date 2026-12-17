# Tasks: refine-agent-guidance

## 1. Configuration
- [x] 1.1 #29: per-operation relabel ids in `check` and `statement`. Proof: `test_configuration__relabel_statement_per_operation__two_relabels_into_one_label`
- [x] 1.2 #40: suggestions and example keys in `config_key_problem`; one example per configuration in the onboarding guide. Proofs: the `unknown_keys_show_a_valid_path` scenarios

## 2. Access
- [x] 2.1 #41: instruction by case in `identity.resolve`; a line in `docs/clients.md`. Proofs: `test_scopes__claimed_client_allowed_by_the_token__client_outside_the_token_refused`, `..._several_names_refusal_asks_user`

## 3. Write path and contract
- [x] 3.1 #31: optional `statement` in `tools.v1.json`, the adapter and `writes.supersede`. Proofs: the `supersede_with_the_clients_sentence` scenarios, `test_tool_contract__supersede_statement_input__contract_accepts_the_statement`

## 4. Instructions
- [x] 4.1 #57: tightened wording and a compact authority line. Proof: `test_instructions__room_within_the_budget__worst_case_fits_with_a_pin`

## 5. Docs and checks
- [x] 5.1 `CHANGELOG.md`, `SPEC.md`.
- [x] 5.2 `uv run pytest -q`, `uv run ruff check .`, `uv run mypy src`, `openspec validate --all --strict`.
