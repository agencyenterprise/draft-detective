#!/usr/bin/env bash
# Creates what Pulumi needs before the first `pulumi up`, once per AWS account and
# region: an S3 bucket for the state and a KMS key that encrypts the stack's secrets.
# Safe to run again: it skips what already exists, and tags both again.
#
#   infra/scripts/bootstrap-state.sh <region> [Key=Value ...]
#   e.g. infra/scripts/bootstrap-state.sh us-east-1 CostCenter=research
#
# The optional Key=Value pairs tag the bucket and the key, so an account that
# splits its bill by tag counts them with the stack (give the same tags to the
# stack's aws:defaultTags).
#
# Uses your current AWS credentials (AWS_PROFILE or the default profile).
set -euo pipefail

region="${1:?usage: $0 <region> [Key=Value ...]}"
shift
s3_tags=()
kms_tags=()
for pair in "$@"; do
  case "$pair" in
    ?*=*) ;;
    *) echo "Not a Key=Value tag: $pair" >&2; exit 2 ;;
  esac
  s3_tags+=("{Key=${pair%%=*},Value=${pair#*=}}")
  kms_tags+=("TagKey=${pair%%=*},TagValue=${pair#*=}")
done
account="$(aws sts get-caller-identity --query Account --output text)"
bucket="draft-detective-pulumi-state-${account}-${region}"
alias="alias/draft-detective-pulumi"

if aws s3api head-bucket --bucket "$bucket" --region "$region" 2>/dev/null; then
  echo "State bucket exists: $bucket"
else
  if [ "$region" = "us-east-1" ]; then
    aws s3api create-bucket --bucket "$bucket" --region "$region" >/dev/null
  else
    aws s3api create-bucket --bucket "$bucket" --region "$region" \
      --create-bucket-configuration "LocationConstraint=$region" >/dev/null
  fi
  echo "Created state bucket: $bucket"
fi
# Every run, so a run cut short before these finishes them on the next one.
aws s3api put-bucket-versioning --bucket "$bucket" --region "$region" \
  --versioning-configuration Status=Enabled
aws s3api put-bucket-encryption --bucket "$bucket" --region "$region" \
  --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"aws:kms"}}]}'
aws s3api put-public-access-block --bucket "$bucket" --region "$region" \
  --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
if [ ${#s3_tags[@]} -gt 0 ]; then
  aws s3api put-bucket-tagging --bucket "$bucket" --region "$region" \
    --tagging "TagSet=[$(IFS=,; echo "${s3_tags[*]}")]"
fi

if aws kms describe-key --key-id "$alias" --region "$region" >/dev/null 2>&1; then
  echo "Secrets key exists: $alias"
else
  key_id="$(aws kms create-key --region "$region" \
    --description "Encrypts Draft Detective's Pulumi stack secrets" \
    --query KeyMetadata.KeyId --output text)"
  aws kms create-alias --alias-name "$alias" --target-key-id "$key_id" --region "$region"
  echo "Created secrets key: $alias"
fi
if [ ${#kms_tags[@]} -gt 0 ]; then
  aws kms tag-resource --key-id "$(aws kms describe-key --key-id "$alias" --region "$region" \
    --query KeyMetadata.KeyId --output text)" --region "$region" \
    --tags "${kms_tags[@]}"
fi

cat <<EOF

Next, from infra/:
  pulumi login 's3://${bucket}?region=${region}'
  pulumi stack init <stack> --secrets-provider 'awskms://${alias}?region=${region}'
  pulumi config set aws:region ${region}
EOF
for pair in "$@"; do
  echo "  pulumi config set --path 'aws:defaultTags.tags.${pair%%=*}' '${pair#*=}'"
done
