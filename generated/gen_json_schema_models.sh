#! /bin/bash

CMD=(
  datamodel-codegen
  --input extended_stac_item_schema.json
  --input-file-type jsonschema
  --output Stac.py
  --target-python-version 3.14
  --use-standard-collections
  --formatters ruff-check ruff-format
  --allow-remote-refs
  --reuse-model
  --use-decimal-for-multiple-of
  --use-annotated
  --use-missing-sentinel
  --strict-nullable
  --collapse-root-models
  --allof-class-hierarchy if-no-conflict

  --allof-merge-mode all

  --use-generic-container-types


  --use-serialize-as-any

  --use-specialized-enum
  --use-unique-items-as-set
  --use-field-description
  --use-field-description-example
  --allow-population-by-field-name

  --enable-command-header
  --enable-generated-header-marker
  --enable-version-header
  --naming-strategy primary-first
  --target-pydantic-version 2.12
  --use-schema-description
  --use-generic-base-class
  --use-exact-imports
  --use-standard-primitive-types

  --use-root-model-type-alias
  --use-type-alias-type
  --input-model-ref-strategy reuse-all

  --external-ref-mapping https://geojson.org/schema/Geometry.json#Geometry=geojson_pydantic https://geojson.org/schema/Feature.json#Feature=geojson_pydantic

  # --use-title-as-name

  # --class-name Item
  # --class-name-affix-scope models

  # --output-datetime-class AwareDatetime


  # --use-root-model-sequence-interface

  # --generate-schema-validators
  # --emit-model-metadata model_metadata.json

  # --collapse-root-models-name-strategy parent
  # --debug

)

"${CMD[@]}"

  # --reuse-scope module
  # --collapse-reuse-models