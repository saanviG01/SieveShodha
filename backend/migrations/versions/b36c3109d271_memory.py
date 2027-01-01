from alembic import op

revision = "b36c3109d271"
down_revision = "26b03db02b35"


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("""CREATE TABLE embedding_models (
	revision VARCHAR NOT NULL, 
	info JSONB NOT NULL, 
	loaded TIMESTAMP WITH TIME ZONE, 
	heartbeat TIMESTAMP WITH TIME ZONE, 
	status VARCHAR NOT NULL, 
	id UUID NOT NULL, 
	created TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (revision)
)""")
    op.execute(
        """CREATE INDEX ix_embedding_models_created ON embedding_models (created)"""
    )
    op.execute("""CREATE TABLE embedding_configurations (
	author UUID NOT NULL, 
	data JSONB NOT NULL, 
	id UUID NOT NULL, 
	created TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(author) REFERENCES users (id)
)""")
    op.execute(
        """CREATE INDEX ix_embedding_configurations_author ON embedding_configurations (author)"""
    )
    op.execute(
        """CREATE INDEX ix_embedding_configurations_created ON embedding_configurations (created)"""
    )
    op.execute("""CREATE TABLE embedding_jobs (
	version UUID NOT NULL, 
	content UUID NOT NULL, 
	owner UUID NOT NULL, 
	requester UUID NOT NULL, 
	status VARCHAR NOT NULL, 
	stage VARCHAR NOT NULL, 
	attempts INTEGER NOT NULL, 
	lease UUID, 
	heartbeat TIMESTAMP WITH TIME ZONE, 
	started TIMESTAMP WITH TIME ZONE, 
	finished TIMESTAMP WITH TIME ZONE, 
	due TIMESTAMP WITH TIME ZONE NOT NULL, 
	done INTEGER, 
	total INTEGER, 
	settings JSONB NOT NULL, 
	id UUID NOT NULL, 
	created TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(version) REFERENCES document_versions (id) ON DELETE CASCADE, 
	FOREIGN KEY(content) REFERENCES extracted_contents (id) ON DELETE CASCADE, 
	FOREIGN KEY(owner) REFERENCES users (id), 
	FOREIGN KEY(requester) REFERENCES users (id)
)""")
    op.execute("""CREATE INDEX embedding_due ON embedding_jobs (status, due)""")
    op.execute(
        """CREATE UNIQUE INDEX embedding_pending ON embedding_jobs (version) WHERE status in ('Queued','Processing')"""
    )
    op.execute("""CREATE INDEX ix_embedding_jobs_content ON embedding_jobs (content)""")
    op.execute("""CREATE INDEX ix_embedding_jobs_created ON embedding_jobs (created)""")
    op.execute("""CREATE INDEX ix_embedding_jobs_owner ON embedding_jobs (owner)""")
    op.execute(
        """CREATE INDEX ix_embedding_jobs_requester ON embedding_jobs (requester)"""
    )
    op.execute("""CREATE INDEX ix_embedding_jobs_version ON embedding_jobs (version)""")
    op.execute("""CREATE TABLE memory_entries (
	owner UUID NOT NULL, 
	document UUID NOT NULL, 
	version UUID NOT NULL, 
	content UUID NOT NULL, 
	chunk UUID NOT NULL, 
	position INTEGER NOT NULL, 
	segment INTEGER NOT NULL, 
	start INTEGER NOT NULL, 
	"end" INTEGER NOT NULL, 
	body VARCHAR NOT NULL, 
	digest VARCHAR NOT NULL, 
	kind VARCHAR NOT NULL, 
	status VARCHAR NOT NULL, 
	actor UUID NOT NULL, 
	provenance JSONB NOT NULL, 
	activated TIMESTAMP WITH TIME ZONE, 
	retrieved TIMESTAMP WITH TIME ZONE, 
	hits INTEGER NOT NULL, 
	id UUID NOT NULL, 
	created TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (chunk, segment), 
	CHECK ("end">start AND segment>=0), 
	FOREIGN KEY(owner) REFERENCES users (id), 
	FOREIGN KEY(document) REFERENCES documents (id) ON DELETE CASCADE, 
	FOREIGN KEY(version) REFERENCES document_versions (id) ON DELETE CASCADE, 
	FOREIGN KEY(content) REFERENCES extracted_contents (id) ON DELETE CASCADE, 
	FOREIGN KEY(chunk) REFERENCES document_chunks (id) ON DELETE CASCADE, 
	FOREIGN KEY(actor) REFERENCES users (id)
)""")
    op.execute("""CREATE INDEX ix_memory_entries_actor ON memory_entries (actor)""")
    op.execute("""CREATE INDEX ix_memory_entries_chunk ON memory_entries (chunk)""")
    op.execute("""CREATE INDEX ix_memory_entries_content ON memory_entries (content)""")
    op.execute("""CREATE INDEX ix_memory_entries_created ON memory_entries (created)""")
    op.execute(
        """CREATE INDEX ix_memory_entries_document ON memory_entries (document)"""
    )
    op.execute("""CREATE INDEX ix_memory_entries_owner ON memory_entries (owner)""")
    op.execute("""CREATE INDEX ix_memory_entries_version ON memory_entries (version)""")
    op.execute(
        """CREATE INDEX memory_scope ON memory_entries (owner, status, digest)"""
    )
    op.execute(
        """CREATE INDEX memory_words ON memory_entries USING gin (to_tsvector('simple',body))"""
    )
    op.execute("""CREATE TABLE memory_versions (
	memory UUID NOT NULL, 
	job UUID NOT NULL, 
	model UUID NOT NULL, 
	number INTEGER NOT NULL, 
	active BOOLEAN NOT NULL, 
	vector VECTOR(384) NOT NULL, 
	id UUID NOT NULL, 
	created TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (memory, number), 
	FOREIGN KEY(memory) REFERENCES memory_entries (id) ON DELETE CASCADE, 
	FOREIGN KEY(job) REFERENCES embedding_jobs (id) ON DELETE CASCADE, 
	FOREIGN KEY(model) REFERENCES embedding_models (id)
)""")
    op.execute(
        """CREATE INDEX ix_memory_versions_created ON memory_versions (created)"""
    )
    op.execute("""CREATE INDEX ix_memory_versions_job ON memory_versions (job)""")
    op.execute("""CREATE INDEX ix_memory_versions_memory ON memory_versions (memory)""")
    op.execute("""CREATE INDEX ix_memory_versions_model ON memory_versions (model)""")
    op.execute(
        """CREATE UNIQUE INDEX published_vector ON memory_versions (memory) WHERE active"""
    )
    op.execute("""CREATE TABLE memory_events (
	owner UUID NOT NULL, 
	actor UUID, 
	document UUID NOT NULL, 
	memory UUID, 
	job UUID, 
	action VARCHAR NOT NULL, 
	id UUID NOT NULL, 
	created TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner) REFERENCES users (id), 
	FOREIGN KEY(actor) REFERENCES users (id), 
	FOREIGN KEY(document) REFERENCES documents (id) ON DELETE CASCADE, 
	FOREIGN KEY(memory) REFERENCES memory_entries (id) ON DELETE CASCADE, 
	FOREIGN KEY(job) REFERENCES embedding_jobs (id) ON DELETE CASCADE
)""")
    op.execute("""CREATE INDEX ix_memory_events_actor ON memory_events (actor)""")
    op.execute("""CREATE INDEX ix_memory_events_created ON memory_events (created)""")
    op.execute("""CREATE INDEX ix_memory_events_document ON memory_events (document)""")
    op.execute("""CREATE INDEX ix_memory_events_job ON memory_events (job)""")
    op.execute("""CREATE INDEX ix_memory_events_memory ON memory_events (memory)""")
    op.execute("""CREATE INDEX ix_memory_events_owner ON memory_events (owner)""")
    op.execute("""CREATE TABLE retrieval_logs (
	owner UUID NOT NULL, 
	mode VARCHAR NOT NULL, 
	duration_ms INTEGER NOT NULL, 
	params JSONB NOT NULL, 
	count INTEGER NOT NULL, 
	hidden BOOLEAN NOT NULL, 
	id UUID NOT NULL, 
	created TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner) REFERENCES users (id)
)""")
    op.execute("""CREATE INDEX ix_retrieval_logs_created ON retrieval_logs (created)""")
    op.execute("""CREATE INDEX ix_retrieval_logs_owner ON retrieval_logs (owner)""")
    op.execute("""CREATE TABLE retrieval_results (
	request UUID NOT NULL, 
	generation UUID NOT NULL, 
	rank INTEGER NOT NULL, 
	scores JSONB NOT NULL, 
	id UUID NOT NULL, 
	created TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (request, rank), 
	FOREIGN KEY(request) REFERENCES retrieval_logs (id) ON DELETE CASCADE, 
	FOREIGN KEY(generation) REFERENCES memory_versions (id) ON DELETE CASCADE
)""")
    op.execute(
        """CREATE INDEX ix_retrieval_results_created ON retrieval_results (created)"""
    )
    op.execute(
        """CREATE INDEX ix_retrieval_results_generation ON retrieval_results (generation)"""
    )
    op.execute(
        """CREATE INDEX ix_retrieval_results_request ON retrieval_results (request)"""
    )


def downgrade():
    op.drop_table("retrieval_results")
    op.drop_table("retrieval_logs")
    op.drop_table("memory_events")
    op.drop_table("memory_versions")
    op.drop_table("memory_entries")
    op.drop_table("embedding_jobs")
    op.drop_table("embedding_configurations")
    op.drop_table("embedding_models")
