"""Version-controlled Indeed Job Sync GraphQL operation documents."""

FIND_EMPLOYER_JOBS_PARTNER = """
query FindEmployerJobsPartner($first: Int, $after: String) {
  findEmployerJobsPartner(first: $first, after: $after) {
    edges {
      node {
        id
        sourcedPostingId
        status
      }
    }
    pageInfo {
      hasNextPage
      endCursor
    }
  }
}
""".strip()

CREATE_SOURCED_JOB_POSTINGS = """
mutation CreateSourcedJobPostings($input: CreateSourcedJobPostingsInput!) {
  createSourcedJobPostings(input: $input) {
    results {
      jobPosting {
        id
        sourcedPostingId
      }
      status
    }
  }
}
""".strip()

EXPIRE_SOURCED_JOBS = """
mutation ExpireSourcedJobsBySourcedPostingId($input: ExpireSourcedJobsBySourcedPostingIdInput!) {
  expireSourcedJobsBySourcedPostingId(input: $input) {
    results {
      sourcedPostingId
      status
    }
  }
}
""".strip()

NODE_LOOKUP = """
query NodeLookup($id: ID!) {
  node(id: $id) {
    id
  }
}
""".strip()
